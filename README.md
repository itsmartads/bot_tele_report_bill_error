# 🤖 Hướng Dẫn Sử Dụng Bot Báo Lỗi Telegram

## 📦 Quản Lý Chiến Dịch

### 1. Tạo Chiến Dịch Mới

**Lệnh:** `/create_campaign`

**Cách sử dụng:**

1. Gửi lệnh `/create_campaign`
2. Bot sẽ yêu cầu nhập 3 dòng:
   ```
   Tên chiến dịch
   Sheet ID
   Folder ID
   ```

**Ví dụ:**

```
/create_campaign

Black Friday 2025
1abc-XYZ123_defGHI456
1uvw-ABC789_xyzDEF012
```

**Lưu ý:**

- **Sheet ID**: Lấy từ URL Google Sheet
  - URL: `https://docs.google.com/spreadsheets/d/[SHEET_ID]/edit`
- **Folder ID**: Lấy từ URL Google Drive Folder
  - URL: `https://drive.google.com/drive/folders/[FOLDER_ID]`
- Bot sẽ tự động validate Sheet ID và Folder ID
- Share quyền **Editor** cho Service Account email (tìm trong file `credentials.json`)

---

### 2. Xem Danh Sách Chiến Dịch

**Lệnh:** `/list_campaigns`

Hiển thị tất cả chiến dịch đã tạo với link trực tiếp đến Google Sheet và Drive Folder.

**Kết quả:**

```
📋 Danh sách chiến dịch:

1. Black Friday 2025
 Sheet ID: 1abc-XYZ123...
 Folder ID: 1uvw-ABC789...
 Sheet Link: [Mở Sheet]
 Folder Link: [Mở Folder]
```

---

### 3. Xóa Chiến Dịch (Cần Mật Khẩu)

**Lệnh:** `/delete_campaign <password>`

**Cách sử dụng:**

```
/delete_campaign your_secure_password_here
```

**Quy trình:**

1. Gửi lệnh với mật khẩu đúng
2. Bot hiển thị danh sách chiến dịch dạng nút bấm
3. Chọn chiến dịch cần xóa
4. Có thể tiếp tục xóa nhiều chiến dịch hoặc gõ `/cancel` để thoát

**Lưu ý:**

- Mật khẩu được cấu hình trong file `.env`
- Tin nhắn chứa password sẽ bị xóa ngay để tránh lộ thông tin
- Nếu sai password, phải gửi lại từ đầu

---

### 4. Import Nhiều Chiến Dịch

**Lệnh:** `/import_campaign <sheet_id> <folder_id>`

**Cách sử dụng:**

```
/import_campaign 1xyz-ABC123_defGHI456 LKJCIO-12312NA_1dalsdk
```

**Cấu trúc Google Sheet để import:**

| Index | Name       | Sheet ID | Folder ID |
| ----- | ---------- | -------- | --------- |
| 1     | Campaign A | 1abc...  | 1def...   |
| 2     | Campaign B | 1ghi...  | 1jkl...   |
| 3     | Campaign C | 1mno...  | 1pqr...   |

**Quy trình:**

1. Tạo Google Sheet với 4 cột: `Index`, `Name`, `Sheet ID`, `Folder ID`
2. Điền thông tin các chiến dịch
3. Share quyền **Viewer** cho Service Account
4. Gửi lệnh `/import_campaign` với Sheet ID
5. Bot sẽ báo cáo kết quả:
   - Số chiến dịch thêm thành công
   - Số chiến dịch bị trùng tên (bỏ qua)
   - Số chiến dịch lỗi (Sheet/Folder ID không hợp lệ)

---

## 🧾 Báo Lỗi

### Phương Án 1: Báo Lỗi Nhanh (Khuyến Nghị) ⚡

**Lệnh:** `/report_error_fast`

**Cách sử dụng:**
Gửi 1 tin nhắn chứa đầy đủ thông tin + kèm 1 ảnh bill/hóa đơn

**Cấu trúc:**

```
/report_error_fast
Tên chiến dịch: Black Friday 2025
Tên cửa hàng: Cửa hàng Vinamilk Quận 3
Tên tài khoản: Tran Van A
Tên khách hàng: Nguyễn Thi B
SĐT khách hàng: 0912345678
Mã hóa đơn: HD12345
```

➕ **Đính kèm ảnh bill/hóa đơn**

**Hoặc gửi ảnh với Caption:**
Gửi ảnh kèm caption có cấu trúc như trên (không cần gõ `/report_error_fast`)

**Ưu điểm:**

- ⚡ Nhanh nhất: chỉ 1 lần gửi
- ✅ Tiện lợi cho người dùng thường xuyên
- 📋 Có thể lưu template và chỉ thay đổi thông tin

**Lưu ý:**

- Phải viết đúng tên các trường (không phân biệt hoa thường)
- Bắt buộc phải có đủ 6 trường thông tin
- Phải đính kèm 1 ảnh bill/hóa đơn

---

### Phương Án 2: Báo Lỗi Từng Bước 🔄

**Lệnh:** `/report_error`

**Cách sử dụng:**
Bot sẽ hỏi từng thông tin một:

1. **Gửi lệnh:** `/report_error`
2. **Nhập tên chiến dịch:** `Black Friday 2025`
3. **Nhập tên cửa hàng:** `Cửa hàng Vinamilk Quận 3`
4. **Nhập tên tài khoản:** `Tran Van A`
5. **Nhập tên khách hàng:** `Nguyễn Thi B`
6. **Nhập SĐT khách hàng:** `0912345678`
7. **Nhập mã hóa đơn:** `HD12345`
8. **Gửi ảnh bill/hóa đơn**

**Ưu điểm:**

- 📝 Dễ dàng cho người mới
- ✅ Bot hướng dẫn từng bước
- 🔍 Validate từng thông tin

**Hủy bỏ:**
Gõ `/cancel` bất cứ lúc nào để hủy

---

### Kết Quả Báo Lỗi

Sau khi báo lỗi thành công:

```
✅ Báo lỗi thành công cho chiến dịch Black Friday 2025

📸 Xem ảnh: https://drive.google.com/uc?export=view&id=...
```

**Dữ liệu được lưu:**

- ✅ Google Sheet: Tự động thêm dòng mới với thông tin
- ✅ Google Drive: Ảnh bill/hóa đơn được upload và public
- ✅ Link ảnh: Được ghi vào cột cuối cùng trong Sheet

**Cấu trúc dữ liệu trong Sheet:**

| Index | Tên Cửa Hàng | Tài Khoản | Khách Hàng | SĐT     | Mã Hóa Đơn | Link Ảnh    |
| ----- | ------------ | --------- | ---------- | ------- | ---------- | ----------- |
| 1     | CH Quận 3    | Tran A    | Nguyen B   | 0912... | HD123      | https://... |

---

## 🛠️ Các Lệnh Khác

### Hủy Thao Tác

**Lệnh:** `/cancel`

Hủy bất kỳ thao tác nào đang thực hiện:

- Tạo chiến dịch
- Xóa chiến dịch
- Báo lỗi từng bước
- Báo lỗi nhanh

---

### Hiển Thị Hướng Dẫn

**Lệnh:** `/help`

Hiển thị hướng dẫn ngắn gọn về các lệnh cơ bản

---

## ⚠️ Xử Lý Lỗi Thường Gặp

### 1. "Sheet ID không hợp lệ"

**Nguyên nhân:**

- Sheet ID sai
- Service Account chưa được share quyền

**Giải pháp:**

- Kiểm tra lại Sheet ID
- Share quyền **Editor** cho Service Account email

---

### 2. "Folder ID không hợp lệ"

**Nguyên nhân:**

- Folder ID sai
- Service Account chưa được share quyền

**Giải pháp:**

- Kiểm tra lại Folder ID
- Share quyền **Editor** cho Service Account email

---

### 3. "Không tìm thấy chiến dịch"

**Nguyên nhân:**

- Tên chiến dịch không khớp (phân biệt hoa thường trong tên)

**Giải pháp:**

- Dùng `/list_campaigns` để xem tên chính xác
- Copy-paste tên chiến dịch để đảm bảo chính xác

---

### 4. "Thiếu thông tin" (khi dùng /report_error_fast)

**Nguyên nhân:**

- Không đủ 6 trường thông tin
- Sai cú pháp tên trường

**Giải pháp:**

- Đảm bảo có đủ 6 trường:
  - Tên chiến dịch
  - Tên cửa hàng
  - Tên tài khoản
  - Tên khách hàng
  - SĐT khách hàng
  - Mã hóa đơn
- Viết đúng cú pháp: `Tên trường: Giá trị`

---

### 5. "Lỗi khi upload ảnh"

**Nguyên nhân:**

- Kết nối mạng không ổn định
- Service Account không có quyền upload vào Drive Folder

**Giải pháp:**

- Thử lại
- Kiểm tra quyền của Service Account trên Folder

---

## 💡 Tips & Tricks

### 1. Tạo Template Báo Lỗi Nhanh

Lưu sẵn template vào Saved Messages của Telegram:

```
/report_error_fast
Tên chiến dịch: [TÊN CHIẾN DỊCH]
Tên cửa hàng: [TÊN CỬA HÀNG]
Tên tài khoản: [TÀI KHOẢN]
Tên khách hàng: [KHÁCH HÀNG]
SĐT khách hàng: [SĐT]
Mã hóa đơn: [MÃ HÓA ĐƠN]
```

Mỗi lần báo lỗi chỉ cần copy và thay đổi thông tin.

---

### 2. Sử Dụng Bot Trong Group

- Thêm bot vào group
- Tất cả thành viên có thể báo lỗi
- Admin quản lý chiến dịch bằng password

---

### 3. Backup Dữ Liệu

- Dữ liệu lưu trong file `campaigns.json`
- Backup file này định kỳ
- Hoặc dùng `/import_campaign` để restore từ Google Sheet

---

### 4. Bảo Mật Password

- Đổi password mặc định trong file `.env`
- Không share password công khai
- Chỉ admin mới biết password xóa chiến dịch

---

## 📞 Hỗ Trợ

Nếu gặp vấn đề:

1. Kiểm tra log của bot (terminal đang chạy)
2. Xem lại hướng dẫn phần "Xử Lý Lỗi"
3. Đảm bảo Service Account có đủ quyền

---

## 📝 Changelog

### Version 1.0

- ✅ Quản lý chiến dịch (tạo, xem, xóa)
- ✅ Báo lỗi nhanh và từng bước
- ✅ Import hàng loạt chiến dịch
- ✅ Xóa tin nhắn chứa password tự động
- ✅ Upload ảnh lên Google Drive
- ✅ Ghi dữ liệu vào Google Sheets

---

## 📄 License

MIT License - Tự do sử dụng và chỉnh sửa
