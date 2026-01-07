import os
import re
import json
import logging
from io import BytesIO
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
    ConversationHandler,
    CallbackQueryHandler,
)
import gspread
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
import asyncio

# ========== CONFIG ==========
load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CREDENTIALS_FILE = "credentials.json"
CAMPAIGN_FILE = "campaigns.json"
DELETE_PASSWORD = os.getenv("DELETE_PASSWORD", '')  # Mật khẩu mặc định, nên đặt trong .env

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]


# ========== GOOGLE SERVICES ==========
def get_gspread_client():
    credentials = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=SCOPES)
    return gspread.authorize(credentials)


def get_drive_service():
    credentials = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=SCOPES)
    return build("drive", "v3", credentials=credentials)


# ========== DATA STORAGE ==========
def load_campaigns():
    if not os.path.exists(CAMPAIGN_FILE):
        return []
    with open(CAMPAIGN_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_campaigns(data):
    with open(CAMPAIGN_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ========== GOOGLE DRIVE / SHEET HELPERS ==========
def upload_to_drive(folder_id, filename, file_stream):
    try:
        service = get_drive_service()
        file_metadata = {"name": filename, "parents": [folder_id]}
        media = MediaIoBaseUpload(file_stream, mimetype="image/jpeg")
        file = (
            service.files()
            .create(body=file_metadata, media_body=media, fields="id", supportsAllDrives=True)
            .execute()
        )
        file_id = file.get("id")

        # Set permission public
        try:
            service.permissions().create(
                fileId=file_id,
                body={"type": "anyone", "role": "reader"},
                supportsAllDrives=True
            ).execute()
        except Exception as e:
            logger.warning(f"Không thể set permission public cho file {file_id}: {e}")

        return f"https://drive.google.com/uc?export=view&id={file_id}"
    except Exception as e:
        logger.error(f"Lỗi upload ảnh: {e}")
        return None


def record_to_sheet(sheet_id, values):
    try:
        gc = get_gspread_client()
        sh = gc.open_by_key(sheet_id)
        worksheet = sh.sheet1

        all_rows = worksheet.get_all_values()
        next_index = max(1, len(all_rows))
        row_to_append = [str(next_index)] + values

        worksheet.append_row(row_to_append, value_input_option="RAW")
        return True
    except Exception as e:
        logger.error(f"Lỗi ghi dữ liệu vào Sheet: {e}")
        return False


# ========== STATES ==========
CREATE_DATA = 1
DELETE_SELECT = 2
REPORT_NAME, REPORT_STORE, REPORT_ACCOUNT, REPORT_CUSTOMER, REPORT_PHONE, REPORT_INVOICE, REPORT_PHOTO = range(3, 10)


# ========== CREATE CAMPAIGN ==========
async def create_campaign_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Tạo chiến dịch mới\n\n"
        "Nhập 3 dòng theo thứ tự:\n"
        "1️⃣ Tên chiến dịch\n"
        "2️⃣ Sheet ID\n"
        "3️⃣ Folder ID\n\n"
        "Ví dụ:\n"
        "Black Friday 2025\n"
        "1abcXYZ...\n"
        "1defUVW..."
    )
    return CREATE_DATA


async def create_data_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = update.message.text.strip().split("\n")

    if len(lines) < 3:
        await update.message.reply_text(
            "⚠️ Thiếu dữ liệu.\nVui lòng nhập đúng 3 dòng:\n"
            "Tên chiến dịch\nSheet ID\nFolder ID"
        )
        return CREATE_DATA

    name, sheet_id, folder_id = map(str.strip, lines[:3])

    campaigns = load_campaigns()
    if any(c["name"].lower() == name.lower() for c in campaigns):
        await update.message.reply_text("⚠️ Chiến dịch này đã tồn tại. Vui lòng nhập lại với tên khác.")
        return CREATE_DATA

    # Validate Sheet ID
    try:
        gc = get_gspread_client()
        gc.open_by_key(sheet_id)
    except Exception as e:
        await update.message.reply_text(f"❌ Sheet ID không hợp lệ.\nLỗi: {e}")
        return CREATE_DATA

    # Validate Folder ID
    try:
        service = get_drive_service()
        service.files().get(fileId=folder_id, supportsAllDrives=True).execute()
    except Exception as e:
        await update.message.reply_text(f"❌ Folder ID không hợp lệ.\nLỗi: {e}")
        return CREATE_DATA

    campaigns.append({
        "name": name,
        "sheet_id": sheet_id,
        "folder_id": folder_id,
    })
    save_campaigns(campaigns)

    await update.message.reply_text(
        f"Đã tạo chiến dịch <b>{name}</b> thành công.\n\n"
        f"📄 Sheet ID: `{sheet_id}`\n Folder ID: `{folder_id}`",
        parse_mode="HTML"
    )
    return ConversationHandler.END


async def cancel_create(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Đã hủy thao tác tạo chiến dịch.")
    context.user_data.clear()
    return ConversationHandler.END


# ========== LIST CAMPAIGNS ==========
async def list_campaigns(update: Update, context: ContextTypes.DEFAULT_TYPE):
    campaigns = load_campaigns()
    if not campaigns:
        await update.message.reply_text("Hiện chưa có chiến dịch nào.")
        return

    text = "📋 <b>Danh sách chiến dịch:</b>\n\n"
    for i, c in enumerate(campaigns, 1):
        sheet_link = f"https://docs.google.com/spreadsheets/d/{c['sheet_id']}"
        folder_link = f"https://drive.google.com/drive/folders/{c['folder_id']}"
        text += (
            f"{i}. *{c['name']}*\n"
            f" Sheet ID: `{c['sheet_id']}`\n"
            f" Folder ID: `{c['folder_id']}`\n"
            f" Sheet Link: [Mở Sheet]({sheet_link})\n"
            f" Folder Link: [Mở Folder]({folder_link})\n\n"
        )
    await update.message.reply_text(text, parse_mode="HTML", disable_web_page_preview=True)


# ========== DELETE CAMPAIGN (với password) ==========
# ========== DELETE CAMPAIGN (Không dùng ConversationHandler) ==========
async def delete_campaign_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.info(f"🔥 Nhận lệnh delete từ user {update.effective_user.id}")
    logger.info(f"🔥 Args: {context.args}")

    # Kiểm tra password
    if not context.args:
        logger.warning("⚠️ Không có mật khẩu!")
        await update.message.reply_text(
            "⚠️ Vui lòng nhập mật khẩu:\n`/delete_campaign <password>`",
            parse_mode="Markdown"
        )
        return

    password = context.args[0].strip()
    logger.info(f"🔥 Password nhận được: '{password}'")
    logger.info(f"🔥 Password cần so sánh: '{DELETE_PASSWORD}'")

    if password != DELETE_PASSWORD:
        logger.warning("❌ Mật khẩu sai!")
        await update.message.reply_text(
            "❌ <b>Mật khẩu không đúng!</b>\n\n"
            f"Password bạn nhập: `{password}`\n"
            f"Password đúng: `{DELETE_PASSWORD}`\n\n"
            "Vui lòng thử lại.",
            parse_mode="HTML"
        )
        return

    campaigns = load_campaigns()
    if not campaigns:
        await update.message.reply_text("Không có chiến dịch nào để xóa.")
        return

    # Tạo keyboard với tên chiến dịch
    keyboard = [
        [InlineKeyboardButton(f"🗑️ {c['name']}", callback_data=f"delete_{i}")]
        for i, c in enumerate(campaigns)
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"🗑️ <b>Chọn chiến dịch cần xóa:</b>\n\n"
        f"Tổng số: {len(campaigns)} chiến dịch",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )
    logger.info(f"✅ Đã hiển thị {len(campaigns)} chiến dịch")


async def delete_campaign_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()  # Xác nhận callback

    logger.info(f"🔥 Callback nhận được: {query.data}")

    campaigns = load_campaigns()

    try:
        # Lấy index từ callback data
        index = int(query.data.replace("delete_", ""))
        logger.info(f"🔥 Index cần xóa: {index}")

        if 0 <= index < len(campaigns):
            deleted_campaign = campaigns[index]
            deleted_name = deleted_campaign["name"]

            # Xóa campaign
            campaigns.pop(index)
            save_campaigns(campaigns)

            logger.info(f"✅ Đã xóa chiến dịch: {deleted_name}")

            # Cập nhật lại danh sách còn lại (nếu có)
            if campaigns:
                keyboard = [
                    [InlineKeyboardButton(f"🗑️ {c['name']}", callback_data=f"delete_{i}")]
                    for i, c in enumerate(campaigns)
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)

                await query.edit_message_text(
                    f"✅ *Đã xóa: {deleted_name}*\n\n"
                    f"🗑️ Còn lại {len(campaigns)} chiến dịch. Chọn tiếp để xóa:",
                    reply_markup=reply_markup,
                    parse_mode="Markdown"
                )
            else:
                # Không còn chiến dịch nào
                await query.edit_message_text(
                    f"✅ *Đã xóa: {deleted_name}*\n\n"
                    f"🎉 Không còn chiến dịch nào.",
                    parse_mode="Markdown"
                )
        else:
            await query.edit_message_text("❌ Lỗi: Index chiến dịch không hợp lệ.")

    except Exception as e:
        logger.error(f"❌ Lỗi khi xóa campaign: {e}")
        await query.edit_message_text(f"❌ Lỗi: {e}")


async def cancel_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Đã hủy thao tác xóa chiến dịch.")
    return ConversationHandler.END


# ========== REPORT ERROR ==========
async def report_error_fast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Xử lý báo lỗi chỉ trong 1 lần gửi (text + ảnh)"""
    if not update.message.caption and not update.message.text:
        await update.message.reply_text("⚠️ Vui lòng gửi nội dung và ảnh hóa đơn kèm theo.")
        return

    # Dữ liệu có thể nằm trong caption (nếu người dùng gửi kèm ảnh) hoặc text
    content = update.message.caption or update.message.text
    lines = [line.strip() for line in content.split("\n") if line.strip()]

    # Gom các trường từ nội dung
    data = {}
    fields = {
        "Tên chiến dịch": "campaign_name",
        "Tên cửa hàng": "store_name",
        "Tên tài khoản": "account",
        "Tên khách hàng": "customer_name",
        "SĐT khách hàng": "customer_phone",
        "Mã hóa đơn": "invoice_code"
    }

    for line in lines:
        for key, field in fields.items():
            if line.lower().startswith(key.lower()):
                value = line.split(":", 1)[-1].strip()
                data[field] = value

    # Kiểm tra đủ dữ liệu
    missing = [k for k, v in fields.items() if v not in data]
    if missing:
        await update.message.reply_text(
            "⚠️ Thiếu thông tin:\n" + "\n".join(f"- {m}" for m in missing)
        )
        return

    campaigns = load_campaigns()
    campaign = next(
        (c for c in campaigns if c["name"].lower() == data["campaign_name"].lower()),
        None
    )

    if not campaign:
        await update.message.reply_text(
            f"❌ Không tìm thấy chiến dịch '{data['campaign_name']}'.\nDùng /list_campaigns để xem danh sách."
        )
        return

    # Lấy ảnh
    if not update.message.photo:
        await update.message.reply_text("⚠️ Bạn phải gửi kèm 1 ảnh bill/hóa đơn.")
        return

    try:
        file = await update.message.photo[-1].get_file()
        file_stream = BytesIO()
        await file.download_to_memory(file_stream)
        file_stream.seek(0)
    except Exception as e:
        logger.error(f"Lỗi tải ảnh: {e}")
        await update.message.reply_text("❌ Lỗi khi tải ảnh, vui lòng thử lại.")
        return

    await update.message.reply_text("📤 Đang upload ảnh lên Drive...")

    filename = f"bill_{file.file_id}.jpg"
    image_url = upload_to_drive(campaign["folder_id"], filename, file_stream)

    if not image_url:
        await update.message.reply_text("❌ Lỗi khi upload ảnh lên Drive.")
        return

    # Ghi vào Google Sheet
    values = [
        data["store_name"],
        data["account"],
        data["customer_name"],
        data["customer_phone"],
        data["invoice_code"],
        image_url,
    ]

    if not record_to_sheet(campaign["sheet_id"], values):
        await update.message.reply_text("❌ Lỗi khi ghi dữ liệu vào Google Sheet.")
        return

    await update.message.reply_text(
        f"✅ Báo lỗi thành công cho chiến dịch *{campaign['name']}*.\n\n📸 Xem ảnh: {image_url}",
        parse_mode="Markdown"
    )


async def report_error_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Nhập tên chiến dịch cần báo lỗi:")
    return REPORT_NAME


async def report_name_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    campaign_name = update.message.text.strip()
    campaigns = load_campaigns()
    campaign = next((c for c in campaigns if c["name"].lower() == campaign_name.lower()), None)

    if not campaign:
        await update.message.reply_text(
            f"❌ Chiến dịch '{campaign_name}' không tồn tại.\n"
            "Dùng /list_campaigns để xem danh sách."
        )
        return REPORT_NAME

    context.user_data['campaign'] = campaign
    await update.message.reply_text("Nhập tên cửa hàng:")
    return REPORT_STORE


async def report_store_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['store_name'] = update.message.text.strip()
    await update.message.reply_text("Nhập tên tài khoản:")
    return REPORT_ACCOUNT


async def report_account_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['account'] = update.message.text.strip()
    await update.message.reply_text("Nhập tên khách hàng:")
    return REPORT_CUSTOMER


async def report_customer_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['customer_name'] = update.message.text.strip()
    await update.message.reply_text("Nhập SĐT khách hàng:")
    return REPORT_PHONE


async def report_phone_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['customer_phone'] = update.message.text.strip()
    await update.message.reply_text("Nhập mã hóa đơn:")
    return REPORT_INVOICE


async def report_invoice_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['invoice_code'] = update.message.text.strip()
    await update.message.reply_text("Gửi ảnh bill/hóa đơn:")
    return REPORT_PHOTO


async def report_photo_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.photo:
        await update.message.reply_text("⚠️ Vui lòng gửi ảnh hợp lệ:")
        return REPORT_PHOTO

    campaign = context.user_data['campaign']

    try:
        file = await update.message.photo[-1].get_file()
        file_stream = BytesIO()
        await file.download_to_memory(file_stream)
        file_stream.seek(0)
    except Exception as e:
        logger.error(f"Lỗi khi tải ảnh: {e}")
        await update.message.reply_text("❌ Lỗi khi tải ảnh. Vui lòng thử lại.")
        return REPORT_PHOTO

    await update.message.reply_text("📤 Đang upload ảnh lên Drive...")
    filename = f"bill_{file.file_id}.jpg"
    image_url = upload_to_drive(campaign["folder_id"], filename, file_stream)

    if not image_url:
        await update.message.reply_text("❌ Lỗi khi upload ảnh lên Drive.")
        context.user_data.clear()
        return ConversationHandler.END

    values = [
        context.user_data['store_name'],
        context.user_data['account'],
        context.user_data['customer_name'],
        context.user_data['customer_phone'],
        context.user_data['invoice_code'],
        image_url,
    ]

    if not record_to_sheet(campaign["sheet_id"], values):
        await update.message.reply_text("❌ Lỗi khi ghi dữ liệu vào Google Sheet.")
        context.user_data.clear()
        return ConversationHandler.END

    await update.message.reply_text(
        f"✅ Báo lỗi thành công cho chiến dịch *{campaign['name']}*.\n\n📸 Xem ảnh: {image_url}",
        parse_mode="Markdown"
    )

    context.user_data.clear()
    return ConversationHandler.END


async def cancel_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Đã hủy thao tác báo lỗi.")
    context.user_data.clear()
    return ConversationHandler.END


# ========== IMPORT CAMPAIGNS ==========
async def import_campaigns(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Kiểm tra cú pháp
    if not context.args:
        await update.message.reply_text("⚠️ Vui lòng nhập đúng cú pháp:\n`/import_campaign <sheet_id>`",
                                        parse_mode="Markdown")
        return

    import_sheet_id = context.args[0].strip()
    await update.message.reply_text(f"📥 Đang import chiến dịch từ sheet `{import_sheet_id}`...", parse_mode="Markdown")

    try:
        gc = get_gspread_client()
        sh = gc.open_by_key(import_sheet_id)
        ws = sh.sheet1
        data = ws.get_all_values()

        if not data or len(data) < 2:
            await update.message.reply_text("⚠️ Sheet không có dữ liệu hoặc thiếu header.")
            return

        header = [h.strip().lower() for h in data[0]]
        required_cols = ["index", "name", "sheet id", "folder id"]
        if any(col not in header for col in required_cols):
            await update.message.reply_text("⚠️ Sheet phải có các cột: `Index, Name, Sheet ID, Folder ID`",
                                            parse_mode="Markdown")
            return

        # Tìm vị trí cột
        col_idx = {col: header.index(col) for col in required_cols}

        campaigns = load_campaigns()
        added = []
        skipped = []
        errors = []

        for row in data[1:]:
            name = "(unknown)"
            try:
                name = row[col_idx["name"]].strip()
                sheet_id = row[col_idx["sheet id"]].strip()
                folder_id = row[col_idx["folder id"]].strip()

                if not name or not sheet_id or not folder_id:
                    continue

                # Kiểm tra trùng tên
                if any(c["name"].lower() == name.lower() for c in campaigns):
                    skipped.append(name)
                    continue

                # Validate Sheet
                try:
                    gc.open_by_key(sheet_id)
                except Exception as e:
                    errors.append(f"{name} (sheet invalid)")
                    continue

                # Validate Folder
                try:
                    service = get_drive_service()
                    service.files().get(fileId=folder_id, supportsAllDrives=True).execute()
                except Exception as e:
                    errors.append(f"{name} (folder invalid)")
                    continue

                campaigns.append({
                    "name": name,
                    "sheet_id": sheet_id,
                    "folder_id": folder_id,
                })
                added.append(name)

            except Exception as e:
                errors.append(f"{name} (error: {e})")
                continue

        save_campaigns(campaigns)

        summary = "✅ *Import hoàn tất!*\n\n"
        summary += f"Thêm mới: {len(added)}\n"
        summary += f"Bỏ qua (trùng tên): {len(skipped)}\n"
        summary += f"Lỗi: {len(errors)}\n\n"

        if added:
            summary += "*Chiến dịch thêm mới:*\n" + "\n".join(f"- {n}" for n in added[:10])
            if len(added) > 10:
                summary += "\n...và nhiều hơn nữa\n\n"

        if skipped:
            summary += "\n*Chiến dịch trùng tên:* \n" + "\n".join(f"- {n}" for n in skipped[:10])

        if errors:
            summary += "\n\n*Chiến dịch lỗi:* \n" + "\n".join(f"- {n}" for n in errors[:10])

        await update.message.reply_text(summary, parse_mode="HTML")

    except Exception as e:
        logger.exception("Lỗi khi import campaigns:")
        await update.message.reply_text(f"❌ Lỗi khi import: {e}")


# ========== HELP COMMAND ==========
async def show_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "<b>Hướng dẫn sử dụng BOT Báo Lỗi</b>\n\n"
        "Báo lỗi thủ công\n"
        "`/bill_report_error` – Nhập từng bước để báo lỗi (tên chiến dịch, cửa hàng, tài khoản, khách hàng...)\n\n"
        "Báo lỗi nhanh (gửi 1 lần)\n"
        "`/bill_report_error_fast` – Gửi 1 tin nhắn chứa đầy đủ thông tin + 1 ảnh bill.\n\n"
        "Cấu trúc mẫu: \n"
        "`/bill_report_error_fast`\n"
        "`Tên chiến dịch: Mars Cool Air H3 MT 2025 | A-MARS-08250155`\n"
        "`Tên cửa hàng: Cửa hàng Vinamilk Quận 3`\n"
        "`Tên tài khoản: Tran A`\n"
        "`Tên khách hàng: Nguyễn B`\n"
        "`SĐT khách hàng: 0912345678`\n"
        "`Mã hóa đơn: HD12345`\n"
        "Kèm theo ảnh bill hoặc hóa đơn.\n\n"
        "Khác\n"
        "`/bill_cancel` – Hủy thao tác đang thực hiện\n"
        "`/bill_start` – Hiển thị hướng dẫn này\n\n"
    )

    await update.message.reply_text(help_text, parse_mode="HTML")


# ========== MAIN ==========
def main():
    application = Application.builder().token(TOKEN).build()

    # Conversations
    conv_create = ConversationHandler(
        entry_points=[CommandHandler("bill_create_campaign", create_campaign_start)],
        states={CREATE_DATA: [MessageHandler(filters.TEXT & ~filters.COMMAND, create_data_received)]},
        fallbacks=[CommandHandler("bill_cancel", cancel_create)],
    )

    conv_report = ConversationHandler(
        entry_points=[CommandHandler("bill_report_error", report_error_start)],
        states={
            REPORT_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_name_received)],
            REPORT_STORE: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_store_received)],
            REPORT_ACCOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_account_received)],
            REPORT_CUSTOMER: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_customer_received)],
            REPORT_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_phone_received)],
            REPORT_INVOICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_invoice_received)],
            REPORT_PHOTO: [MessageHandler(filters.PHOTO, report_photo_received)],
        },
        fallbacks=[CommandHandler("bill_cancel", cancel_report)],
    )

    # Register handlers
    application.add_handler(conv_create)
    application.add_handler(conv_report)

    # DELETE CAMPAIGN - Không dùng ConversationHandler
    application.add_handler(CommandHandler("bill_delete_campaign", delete_campaign_start))
    application.add_handler(CallbackQueryHandler(delete_campaign_callback, pattern=r"^delete_\d+$"))

    # Các handlers khác
    application.add_handler(CommandHandler("bill_list_campaigns", list_campaigns))
    application.add_handler(CommandHandler("bill_import_campaign", import_campaigns))
    application.add_handler(CommandHandler("bill_report_error_fast", report_error_fast))
    application.add_handler(
        MessageHandler(filters.PHOTO & filters.CaptionRegex(r"(?i)Tên chiến dịch"), report_error_fast))
    application.add_handler(CommandHandler("bill_start", show_help))

    logger.info("Bot đang chạy...")
    application.run_polling()


if __name__ == "__main__":
    main()
