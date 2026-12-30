# LiquidDeck (Free Edition)

Biến iPad cũ (chạy được cả **iPad Air 1 · iOS 12.5.7**) thành bảng phím tắt cảm ứng và màn hình theo dõi PC Windows qua Wi-Fi nội bộ. Không cần cài app gì lên iPad, chỉ mở Safari rồi thêm ra màn hình chính là chạy full màn hình.

<p align="center">
  <img src="assets/hero-desk.jpg" alt="LiquidDeck đặt dưới màn hình trên bàn làm việc" width="32%" />
  <img src="assets/ui-monitor.jpg" alt="Giao diện Liquid Glass trên iPad Air 1" width="32%" />
  <img src="assets/ui-robot.jpg" alt="Màn hình khuôn mặt robot trên iPad Air 1" width="32%" />
</p>

*Ảnh chụp thực tế trên iPad Air 1 tại bàn làm việc của mình (bản cá nhân mình đang dùng có thêm màn hình robot giao việc AI & tab theo dõi máy in 3D; bản Free trên GitHub giữ gọn phần bảng nút bấm cảm ứng + PC Monitor).*

---

## Bản Free trên GitHub làm được gì

- **Bảng nút bấm cảm ứng kiểu kính mờ (4 giao diện):** Tahoe, Aurora, Sunset, Obsidian, kèm nút giảm sáng dùng ban đêm.
- **7 loại lệnh điều khiển PC Windows:** mở phần mềm (`.exe`), mở trang web, mở thư mục, gửi tổ hợp phím tắt (`ctrl+c`, `win+shift+s`, `alt+tab`...), lệnh hệ thống (khóa máy, chụp màn hình, Task Manager...), chạy lệnh CMD, và thanh Dock điều khiển nhạc/âm lượng nổi ở đáy màn hình.
- **Trang chỉnh nút trực tiếp trên PC (`/admin`):** thêm/xóa trang, đổi màu, đổi biểu tượng, đổi mã PIN. Trang `/admin` chỉ mở được trên chính máy tính chạy server (`localhost`) để người cùng Wi-Fi không vào sửa bậy.
- **Tab PC Monitor:** xem trực tiếp % CPU, RAM, GPU (NVIDIA), dung lượng ổ cứng, tốc độ mạng, cửa sổ đang mở và các app đang ăn tài nguyên nhiều nhất.
- **Viết JS chuẩn ES5:** chạy mượt trên Safari đời cũ (iOS 12.5.7 trở lên), vuốt trái/phải đổi trang ngay trên màn hình cảm ứng.

**Giới hạn hiện tại của bản Free:**
- Chỉ hỗ trợ PC chạy **Windows** (chưa hỗ trợ macOS/Linux).
- PC và iPad phải nối chung một mạng Wi-Fi (hoặc chung mạng Tailscale).
- Cần máy tính đã cài sẵn **Python 3**.
- Không cài thêm thư viện gì vẫn dùng được toàn bộ nút bấm, RAM, ổ cứng và GPU NVIDIA. Muốn hiện đủ **% CPU, tốc độ mạng và danh sách Top App** trong tab PC Monitor thì cài thêm `psutil` (1 dòng lệnh bên dưới).

---

## Bản Free (GitHub) và Bản đóng gói `.exe` (1-Click)

Nếu ae rành chút kỹ thuật hoặc muốn tự vọc code, cứ kéo bản Free này về xài thoải mái cho mục đích cá nhân.

Nếu ae **không muốn cài Python, không muốn đụng cửa sổ dòng lệnh**, chỉ muốn bấm 1 file `.exe` chạy ngay kèm thêm các tính năng nâng cao mình đang làm riêng cho bàn làm việc:

- **Nhận bản đóng gói `.exe` (1-Click / Pro):** nhắn trực tiếp qua [Fanpage Hà Minh Duy](https://web.facebook.com/profile.php?id=61585158106964)

---

## Cách cài và chạy (3 bước)

### Bước 1: Cài Python 3 trên PC Windows (nếu máy chưa có)
Tải Python 3 miễn phí tại [python.org/downloads](https://www.python.org/downloads/). Lúc cài nhớ tích ô **Add Python to PATH**.

*(Tùy chọn để tab PC Monitor hiện đủ % CPU, tốc độ mạng và Top App)* — mở CMD/PowerShell trong thư mục này và chạy:

```bash
pip install -r requirements.txt
```

### Bước 2: Chạy server trên PC
1. Tải repo này về (bấm nút **Code → Download ZIP** rồi giải nén vào một thư mục cố định, ví dụ `D:\LiquidDeck`).
2. Nhấp đúp file **`Start_LiquidDeck.bat`**.
3. Windows Firewall hiện bảng hỏi quyền mạng thì bấm **Allow access** (chọn mạng Private).
4. Cửa sổ màu đen sẽ hiện:
   - Địa chỉ mở trên **iPad:** `http://192.168.x.x:7788`
   - **Mã PIN** 6 số, tự tạo ở lần chạy đầu. iPad hỏi thì nhập một lần, lần sau nó tự nhớ.
   - Địa chỉ mở trên **PC để chỉnh nút & đổi PIN:** `http://localhost:7788/admin`

### Bước 3: Chạy full màn hình như app thật trên iPad
1. Trên iPad mở **Safari**, gõ đúng địa chỉ `http://192.168.x.x:7788` mà PC vừa hiện.
2. Xoay ngang iPad.
3. Bấm nút **Chia sẻ (Share)** trên thanh Safari → **Thêm vào Màn hình chính (Add to Home Screen)** → **Thêm**.
4. Từ sau cứ mở bằng icon **LiquidDeck** ngoài màn hình chính là mất hẳn thanh địa chỉ Safari.

*Mẹo:* Vào **Cài đặt → Màn hình & Độ sáng → Tự động khóa → Không (Never)** nếu ae đặt iPad cố định trên bàn.

*Lưu ý an toàn:* nút bấm trên iPad chạy lệnh thật trên máy tính, nên mã PIN là bắt buộc. Đừng đưa mã cho người lạ. Mã nằm trong `config.json`, chia sẻ file này cho người khác thì xóa mã trước.

---

## File in 3D vỏ & chân chống iPad (MakerWorld)

Mình thiết kế sẵn bộ khung ốp + chân chống chỉnh góc in 3D để dựng iPad trên bàn làm việc cho gọn dây. Ae có máy in 3D tải file 3MF miễn phí về in tại đây:

- **Tải file 3MF vỏ & chân chống iPad Air 1:** [iPad Air 1 Case with Adjustable Desk Stand (MakerWorld)](https://makerworld.com/en/models/3970006-ipad-air-1-case-with-adjustable-desk-stand#profileId-4630397)
- **Các mẫu in 3D khác của mình:** [makerworld.com/en/@HaDuy](https://makerworld.com/en/@HaDuy)

<p align="center">
  <img src="assets/stand-side.jpg" alt="Khung ốp iPad Air 1 in 3D khoét nút cứng và chân chống chữ U" width="48%" />
  <img src="assets/stand-angle.jpg" alt="Chân chống chỉnh góc ngả dùng ốc M6" width="48%" />
</p>

Ae nào **không có máy in 3D** muốn đặt mình in sẵn đủ bộ khung + chân chống + ốc vít gửi tận nhà thì nhắn qua [Fanpage Facebook](https://web.facebook.com/profile.php?id=61585158106964).

---

## Phụ kiện setup bàn mình đang dùng

Mấy món lặt vặt đi kèm để đi dây và dựng iPad cũ cho gọn bàn (link tiếp thị liên kết Shopee — ae mua qua đây giá không đổi, mình có thêm chút hoa hồng duy trì kênh):

| Món đồ | Dùng để làm gì | Link tham khảo |
|---|---|---|
| Cáp sạc Lightning | Cấp nguồn cố định cho iPad cũ trên bàn | [Xem trên Shopee](https://s.shopee.vn/7AgIEOjuxB) |
| Củ sạc | Nuôi nguồn cho iPad và đồ trên bàn làm việc | [Xem trên Shopee](https://s.shopee.vn/A00TbiwdKA) |
| Giá đỡ iPad | Dựng iPad trên bàn (cho ae không có máy in 3D) | [Xem trên Shopee](https://s.shopee.vn/9V4D0uQuYk) |
| Ốc M6 | Ráp khung và chân chống bản in 3D | [Xem trên Shopee](https://s.shopee.vn/1W1vUGJWPz) |

---

## Liên hệ & Theo dõi

- **Fanpage Facebook:** [https://web.facebook.com/profile.php?id=61585158106964](https://web.facebook.com/profile.php?id=61585158106964)
- **MakerWorld:** [https://makerworld.com/en/@HaDuy](https://makerworld.com/en/@HaDuy)

---

## English quick summary

**LiquidDeck** turns an old iPad (tested on **iPad Air 1 running iOS 12.5.7**) into a touch macro pad and live Windows PC monitor over your local Wi-Fi. No iOS app required — open the local URL in Safari and tap **Add to Home Screen** for full-screen mode.

### What it includes
- 4 glass themes (Tahoe, Aurora, Sunset, Obsidian) + night dim overlay
- Custom pages & buttons edited from `http://localhost:7788/admin` (localhost-only)
- Actions: launch Windows apps, URLs, folders, hotkeys, media keys, system shortcuts, CMD commands
- Live PC Monitor tab: CPU, RAM, NVIDIA GPU, drives, network speed, foreground window, top apps
- Required PIN: a 6-digit code is generated on first run and shown in the server window

### How to run (Windows)
1. Install Python 3 (check **Add Python to PATH**).
2. *(Optional, for full CPU/network/top-apps stats)* run `pip install -r requirements.txt`.
3. Double-click `Start_LiquidDeck.bat` and open the printed `http://<PC-IP>:7788` URL in Safari on your iPad, then enter the PIN shown in the server window.
4. 3D-printable iPad Air 1 stand: [iPad Air 1 Case with Adjustable Desk Stand on MakerWorld](https://makerworld.com/en/models/3970006-ipad-air-1-case-with-adjustable-desk-stand#profileId-4630397) (more models at [@HaDuy](https://makerworld.com/en/@HaDuy))

---

## License

Phát hành theo giấy phép **PolyForm Noncommercial 1.0.0** (xem file [`LICENSE`](LICENSE)).
Ae được dùng, chỉnh sửa và chia sẻ miễn phí cho mục đích **cá nhân, học tập, phi thương mại**. Không được phép đóng gói lại hoặc đem bán thương mại khi chưa có sự đồng ý của tác giả.
