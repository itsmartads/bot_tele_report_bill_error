import os
import logging
import gspread
import io
import asyncio
import re
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
from aiohttp import web

# Tải biến môi trường
load_dotenv()

# Cấu hình chung
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
SHEET_ID = os.getenv("SHEET_ID")
DRIVE_FOLDER_ID = os.getenv("DRIVE_FOLDER_ID")
WEBHOOK_URL = os.getenv("WEBHOOK_URL")

# Cấu hình Logger
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# Xác thực Google API
SCOPES = ['https://www.googleapis.com/auth/spreadsheets', 'https://www.googleapis.com/auth/drive']

credentials = Credentials.from_service_account_file('credentials.json', scopes=SCOPES)

# Khởi tạo Google Sheets và Drive API
gc = gspread.authorize(credentials)
drive_service = build('drive', 'v3', credentials=credentials)

# Kết nối với sheet
try:
    sheet = gc.open_by_key(SHEET_ID).sheet1
    logger.info("✅ Kết nối Google Sheet thành công!")
except Exception as e:
    logger.error(f"❌ Lỗi kết nối Google Sheet: {e}")
    logger.error("Kiểm tra lại SHEET_ID và quyền Service Account!")
    exit()

# Kiểm tra telegram token
if not TOKEN:
    logger.error("FATAL ERROR: TELEGRAM_BOT_TOKEN is missing!")
    exit()
else:
    logger.info(f"✅ Token loaded successfully. (Starts with {TOKEN[:5]}...)")


# Hàm upload ảnh lên Google Drive và trả về link public 
async def upload_to_drive(file_bytes: bytes, filename: str) -> str:
    try:
        file_metadata = {
            'name': filename,
            'parents': [DRIVE_FOLDER_ID]
        }

        media = MediaIoBaseUpload(
            io.BytesIO(file_bytes),
            mimetype='image/jpeg',
            resumable=True
        )

        # Upload file
        file = drive_service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id, webViewLink',
            supportsAllDrives=True
        ).execute()

        file_id = file.get('id')
        direct_link = f"https://drive.google.com/uc?export=view&id={file_id}"

        # Cấp quyền public (nếu lỗi thì bỏ qua, vẫn trả link)
        try:
            drive_service.permissions().create(
                fileId=file_id,
                body={'type': 'anyone', 'role': 'reader'},
                supportsAllDrives=True
            ).execute()
        except Exception as pe:
            logger.warning(f"⚠️ Không set được quyền public: {pe}")

        logger.info(f"✅ Upload thành công: {direct_link}")
        return direct_link

    except Exception as e:
        logger.error(f"❌ Lỗi upload lên Drive: {e}")
        return "Lỗi upload ảnh"


# Hàm ghi dữ liệu vào Google Sheet
async def record_to_sheet(data: dict) -> bool:
    try:
        row = [
            len(sheet.get_all_values()),  # Index tự động tăng
            data['store_name'],
            data['account'],
            data['customer_name'],
            data['customer_phone'],
            data['invoice_code'],
            data['image_url']
        ]
        
        sheet.append_row(row)
        logger.info(f"✅ Đã ghi dữ liệu vào Sheet: {data['store_name']}")
        return True
        
    except Exception as e:
        logger.error(f"❌ Lỗi ghi Sheet: {e}")
        return False


# Hàm parse caption theo định dạng mới
def parse_multiline_caption(caption: str) -> dict:
    """
    Parse caption theo định dạng:
    /error
    Tên cửa hàng: xxx
    Tên tài khoản: xxx
    Tên khách hàng: xxx
    SĐT khách: xxx
    """
    # Loại bỏ /error khỏi đầu caption
    text = caption.replace('/error', '').strip()
    
    # Tạo dictionary để lưu dữ liệu
    data = {}
    
    # Các pattern để tìm kiếm
    patterns = {
        'store_name': r'Tên cửa hàng\s*[:：]\s*(.+)',
        'account': r'Tên tài khoản\s*[:：]\s*(.+)',
        'customer_name': r'Tên khách hàng\s*[:：]\s*(.+)',
        'customer_phone': r'SĐT khách\s*[:：]\s*(.+)',
        'invoice_code': r'Mã h[óo][áa] đơn\s*[:：]\s*(.+)'
    }
    
    # Tìm kiếm từng trường
    for key, pattern in patterns.items():
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            data[key] = match.group(1).strip()
        else:
            data[key] = None
    
    return data


# Xử lý ảnh kèm caption (Phương thức đúng cho Telegram)
async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Xử lý khi user gửi ảnh kèm caption /error"""
    
    # Lấy caption (text kèm ảnh)
    caption = update.message.caption or ""
    reporter = update.message.from_user.username or update.message.from_user.full_name
    timestamp = update.message.date.strftime("%Y-%m-%d %H:%M:%S")
    
    # Kiểm tra caption có bắt đầu bằng /error không
    if not caption.startswith('/error'):
        return  # Bỏ qua nếu không phải lệnh /error
    
    logger.info(f"📸 Nhận được ảnh từ {reporter} với caption: {caption}")
    
    # 1. Parse dữ liệu từ caption
    parsed_data = parse_multiline_caption(caption)
    
    # 2. Kiểm tra dữ liệu đầy đủ
    required_fields = ['store_name', 'account', 'customer_name', 'customer_phone', 'invoice_code']
    missing_fields = [field for field in required_fields if not parsed_data.get(field)]
    
    if missing_fields:
        missing_names = {
            'store_name': 'Tên cửa hàng',
            'account': 'Tên tài khoản',
            'customer_name': 'Tên khách hàng',
            'customer_phone': 'SĐT khách',
            'invoice_code': 'Mã hoá đơn'
        }
        missing_list = ', '.join([missing_names[field] for field in missing_fields])
        
        await update.message.reply_text(
            f"❌ **Thiếu thông tin!**\n\n"
            f"Các trường bị thiếu: {missing_list}\n\n"
            f"**Định dạng đúng:**\n"
            f"Gửi ảnh kèm caption:\n"
            f"```\n"
            f"/error\n"
            f"Tên cửa hàng:\n"
            f"Tên tài khoản:\n"
            f"Tên khách hàng:\n"
            f"SĐT khách:\n"
            f"Mã hoá đơn:\n"
            f"```",
            parse_mode='Markdown'
        )
        return
    
    # 3. Xử lý ảnh đính kèm
    try:
        await update.message.reply_text("⏳ Đang upload ảnh lên Google Drive...")
        
        # Lấy ảnh chất lượng cao nhất
        photo_file = update.message.photo[-1]
        file = await context.bot.get_file(photo_file.file_id)
        
        # Download ảnh về dạng bytes
        file_bytes = await file.download_as_bytearray()
        
        # Tạo tên file unique
        filename = f"bill_{timestamp.replace(':', '-').replace(' ', '_')}_{reporter}.jpg"
        
        # Upload lên Google Drive
        image_url = await upload_to_drive(bytes(file_bytes), filename)
        
        if image_url == "Lỗi upload ảnh":
            await update.message.reply_text(
                "❌ Không thể upload ảnh lên Drive. Kiểm tra quyền Service Account!",
                parse_mode='Markdown'
            )
            return
        
    except Exception as photo_e:
        logger.error(f"❌ Lỗi xử lý ảnh: {photo_e}")
        await update.message.reply_text(
            "❌ Lỗi khi xử lý ảnh. Vui lòng thử lại!",
            parse_mode='Markdown'
        )
        return
    
    # 4. Chuẩn bị dữ liệu
    report_data = {
        "timestamp": timestamp,
        "reporter": reporter,
        "store_name": parsed_data['store_name'],
        "account": parsed_data['account'],
        "customer_name": parsed_data['customer_name'],
        "customer_phone": parsed_data['customer_phone'],
        "invoice_code": parsed_data['invoice_code'],
        "image_url": image_url
    }
    
    # 5. Ghi vào Sheet
    if await record_to_sheet(report_data):
        response_message = (
            f"✅ **Báo cáo lỗi thành công!**\n\n"
            f"**📅 Thời gian:** {timestamp}\n"
            f"**👤 Người báo cáo:** {reporter}\n"
            f"**🏪 Tên CH:** {parsed_data['store_name']}\n"
            f"**💳 Tài khoản:** {parsed_data['account']}\n"
            f"**👥 Tên KH:** {parsed_data['customer_name']}\n"
            f"**📞 SĐT:** {parsed_data['customer_phone']}\n"
            f"**🧾 Mã hoá đơn:** {parsed_data['invoice_code']}\n"
            f"**🖼️ [Xem ảnh bill]({image_url})**"
        )
        await update.message.reply_text(response_message, parse_mode='Markdown')
    else:
        await update.message.reply_text(
            "❌ Lỗi khi lưu dữ liệu vào Sheet! Kiểm tra log.",
            parse_mode='Markdown'
        )


# Hàm /error không kèm ảnh (Hướng dẫn user)
async def error_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Xử lý lệnh /error không có ảnh - Chỉ hướng dẫn"""
    await update.message.reply_text(
        "📸 **Cách báo cáo lỗi:**\n\n"
        "1. Chụp ảnh bill/hóa đơn\n"
        "2. Gửi ảnh vào bot này\n"
        "3. Trong phần **Caption** (mô tả ảnh), nhập:\n\n"
        "```\n"
        "/error\n"
        "Tên cửa hàng:\n"
        "Tên tài khoản:\n"
        "Tên khách hàng:\n"
        "SĐT khách:\n"
        "Mã hoá đơn:\n"
        "```\n\n"
        "**Ví dụ:**\n"
        "```\n"
        "/error\n"
        "Tên cửa hàng: Cửa hàng A\n"
        "Tên tài khoản: tk01\n"
        "Tên khách hàng: Nguyễn Văn A\n"
        "SĐT khách: 0901234567\n"
        "Mã hóa đơn: ASDKLASD\n"
        "```",
        parse_mode='Markdown'
    )


# Custom webhook handler để thêm /health endpoint
async def custom_webhook_app(application: Application):
    """Tạo aiohttp app với cả webhook và health endpoint"""
    
    app = web.Application()
    
    # Health check endpoint
    async def health(request):
        return web.Response(text="OK", status=200)
    
    # Thêm route health
    app.router.add_get("/health", health)
    
    # Thêm webhook handler của Telegram
    async def telegram_webhook(request):
        """Xử lý webhook từ Telegram"""
        try:
            data = await request.json()
            # Sửa: Dùng Update.de_json() trực tiếp
            update = Update.de_json(data, application.bot)
            await application.update_queue.put(update)
            return web.Response(status=200)
        except Exception as e:
            logger.error(f"❌ Error processing webhook: {e}")
            return web.Response(status=500)
    
    app.router.add_post("/webhook", telegram_webhook)
    
    return app


async def main():
    """Chạy bot với webhook"""
    application = Application.builder().token(TOKEN).build()
    
    application.add_handler(CommandHandler("error", error_command_handler))
    application.add_handler(MessageHandler(filters.PHOTO & filters.CaptionRegex(r'^/error'), photo_handler))

    PORT = int(os.getenv("PORT", 10000))
    
    if not WEBHOOK_URL:
        logger.error("❌ WEBHOOK_URL không được set!")
        exit()

    full_webhook_url = f"{WEBHOOK_URL}/webhook"

    logger.info(f"🤖 Bot đang lắng nghe webhook trên port {PORT}")
    logger.info(f"📍 Webhook URL: {full_webhook_url}")
    
    # Khởi tạo application
    await application.initialize()
    await application.start()
    
    # Set webhook trên Telegram
    await application.bot.set_webhook(
        url=full_webhook_url,
        drop_pending_updates=True
    )
    logger.info("✅ Đã set webhook trên Telegram")
    
    # Tạo custom webapp với cả webhook và health
    webapp = await custom_webhook_app(application)
    
    # Chạy web server
    runner = web.AppRunner(webapp)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    
    logger.info(f"✅ Server đang chạy:")
    logger.info(f"  - Webhook: http://0.0.0.0:{PORT}/webhook")
    logger.info(f"  - Health: http://0.0.0.0:{PORT}/health")
    
    # Giữ bot chạy mãi mãi
    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, SystemExit):
        logger.info("🛑 Đang dừng bot...")
    finally:
        await runner.cleanup()
        await application.stop()
        await application.shutdown()


if __name__ == '__main__':
    asyncio.run(main())