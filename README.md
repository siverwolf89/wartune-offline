# Wartune Reborn - Portable Package

Bản đóng gói portable — đã bao gồm Python và uv, không cần cài thêm.

## Cấu trúc thư mục

```
Wartune-Clean/
├── python/              # Python portable (3.12)
├── uv.exe               # uv package manager
├── server/              # Game server
│   ├── src/            # Source code
│   ├── portal/         # Web portal
│   ├── data/           # Database sạch
│   └── tools/          # Utilities
├── flash-player/        # Flash Player
├── SETUP.bat           # Cài đặt lần đầu
├── START-GAME.bat      # Khởi động game
├── PLAY-FLASH.bat      # Mở game
├── RESTART-SERVER.bat  # Restart server
├── FIX-LOADING.bat     # Fix loading 99%
└── Wartune Reborn CDN (English v1.20261101)/  # CDN assets (download riêng)
```

## Yêu cầu hệ thống

- **Windows 10/11** (64-bit)
- **7GB+ disk space** (cho CDN assets)
- **Không cần cài Python** — đã có sẵn trong package

## Cài đặt lần đầu

### 1. Download CDN assets (9.6 GB)

CDN assets không có trong package vì quá lớn. Bạn cần download/copy riêng:

- Tìm file `Wartune Reborn CDN (English v1.20261101).zip` hoặc folder tương tự
- Giải nén vào `Wartune-Clean/`
- Kết quả phải là: `Wartune-Clean/Wartune Reborn CDN (English v1.20261101)/`

### 2. Chạy SETUP.bat

Double-click `SETUP.bat` — sẽ tự động:
- Kiểm tra Python và uv (đã có sẵn)
- Cài dependencies
- Khởi tạo database

### 3. Chơi game

Double-click `START-GAME.bat` — sẽ tự động:
- Khởi động server và portal
- Mở Flash Player với game

## Tạo account mới

Lần đầu vào game, bạn sẽ thấy màn hình đăng ký. Tạo account mới:
- Username: bất kỳ
- Password: bất kỳ
- Server: chọn server có sẵn

## Troubleshooting

### Game không load (99%)
- Chạy `FIX-LOADING.bat` để xóa cache lỗi
- Check CDN folder có đúng vị trí không

### Server không start
- Check `python/python.exe` có tồn tại không
- Check `uv.exe` có tồn tại không
- Check ports 8080, 8090, 5000, 5001, 843 không bị chiếm

### CDN 404 errors
- Check `Wartune Reborn CDN (English v1.20261101)/` có trong `Wartune-Clean/` không
- Check portal.py có đúng path không

## Ghi chú

- **Database sạch** — không có accounts của người tạo
- **Events đã mở vĩnh viễn** — tất cả timed events active
- **Recharge** — dùng portal `/nap` để nạp ảo
- **Bot** — có sẵn `tools/wartune_bot.py` nếu muốn bot online
- **Python portable** — không cần cài Python system-wide

## Hỗ trợ

Nếu gặp lỗi, check:
1. Server log: `server/logs/`
2. Portal log: terminal đang chạy portal
3. Flash Player log: `%LOCALAPPDATA%\flashplayer\`
