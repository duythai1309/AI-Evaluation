"""
Tạo tài khoản trực tiếp từ CLI — bỏ qua whitelist domain và bước xác thực email.

Đây là đường DUY NHẤT cấp cờ superuser (cần cho /api/admin/*), và là lối thoát
khi dịch vụ gửi email hỏng.

Dùng (từ root repo):
    python -m backend.app.scripts.create_user --email a@b.com --name "A B" --superuser
    python -m backend.app.scripts.create_user --email a@b.com --password 'mat-khau' --promote
"""
from __future__ import annotations

import argparse
import getpass
import sys

from ..core.security import hash_password
from ..repositories import auth as authModel, user as userModel

MIN_PASSWORD_LEN = 10


def main() -> int:
    parser = argparse.ArgumentParser(description="Tạo tài khoản Eval Platform")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default=None, help="Mặc định lấy phần trước @ của email")
    parser.add_argument("--password", default=None, help="Bỏ trống sẽ hỏi kín trên terminal")
    parser.add_argument(
        "--superuser", action="store_true", help="Cấp quyền superuser (dùng /api/admin/*)"
    )
    parser.add_argument(
        "--promote",
        action="store_true",
        help="Tài khoản đã tồn tại thì cập nhật mật khẩu/cờ thay vì báo lỗi",
    )
    args = parser.parse_args()

    authModel.ensure_auth_tables()

    email = args.email.strip().lower()
    password = args.password or getpass.getpass("Mật khẩu: ")
    if len(password) < MIN_PASSWORD_LEN:
        print(f"Mật khẩu phải từ {MIN_PASSWORD_LEN} ký tự.", file=sys.stderr)
        return 2

    existing = userModel.find_by_email(email)
    if existing and not args.promote:
        print(f"Email '{email}' đã tồn tại. Thêm --promote để cập nhật.", file=sys.stderr)
        return 1

    if existing:
        userModel.set_password(existing["id"], hash_password(password))
        user_id = existing["id"]
    else:
        user = userModel.create(
            email, args.name or email.split("@")[0], hash_password(password)
        )
        if user is None:
            print(f"Không tạo được '{email}'.", file=sys.stderr)
            return 1
        user_id = user["id"]

    # Bỏ qua xác thực email: tài khoản tạo bằng CLI dùng được ngay
    userModel.mark_verified(user_id)
    if args.superuser:
        userModel.set_superuser(user_id)

    print(f"OK: {email} (id={user_id}, superuser={args.superuser})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
