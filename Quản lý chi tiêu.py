"""Quản lý chi tiêu cá nhân - Chủ đề 5.1 (Tkinter) + 5.3 (SQLite) - bản tối ưu.
Cấu trúc:
  - Hàm kiểm tra dữ liệu (thuần Python, không phụ thuộc giao diện)
  - KhoDuLieu : toàn bộ thao tác SQLite
  - UngDung   : giao diện Tkinter, chỉ gọi KhoDuLieu và các hàm kiểm tra
"""
import sqlite3
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import messagebox, ttk
DANH_MUC = ["Ăn uống", "Đi lại", "Học tập", "Giải trí", "Mua sắm", "Nhà trọ", "Khác"]
# Tệp CSDL luôn nằm cạnh file mã, không phụ thuộc thư mục đang chạy lệnh
DB_FILE = Path(__file__).with_name("chitieu.db")
TIEN_TOI_DA = 10**12
# Kiểu xem -> (định dạng strptime, số ký tự của chuỗi ISO, mẫu hiển thị)
KIEU_XEM = {
    "Ngày": ("%Y-%m-%d", 10, "YYYY-MM-DD"),
    "Tháng": ("%Y-%m", 7, "YYYY-MM"),
    "Năm": ("%Y", 4, "YYYY"),
}
# ---------- Kiểm tra dữ liệu ----------
class LoiNhap(ValueError):
    """Dữ liệu người dùng nhập không hợp lệ (thông điệp dùng để hiện cho người dùng)."""
def chuan_hoa_ky(kieu, text, thong_diep=None):
    """Kiểm tra và chuẩn hóa chuỗi ngày/tháng/năm về dạng ISO có đệm số 0.
    '2026-2-5' -> '2026-02-05'. Sai định dạng hoặc ngày không tồn tại -> LoiNhap.
    """
    mau, do_dai, hien_thi = KIEU_XEM[kieu]
    try:
        d = datetime.strptime(text.strip(), mau)
    except ValueError:
        raise LoiNhap(thong_diep or f"Ô lọc kiểu '{kieu}' phải đúng dạng {hien_thi}") from None
    return d.isoformat()[:do_dai]  # isoformat luôn đệm số 0, năm đủ 4 chữ số
def doc_so_tien(text):
    """Đổi chuỗi sang số nguyên dương; chấp nhận dấu . , và khoảng trắng ngăn cách nghìn."""
    s = text.strip().replace(".", "").replace(",", "").replace(" ", "")
    # isascii() loại các ký tự như '²' mà isdecimal/isdigit có thể chấp nhận
    if not (s.isascii() and s.isdecimal()) or not 0 < int(s) <= TIEN_TOI_DA:
        raise LoiNhap("Số tiền phải là số nguyên dương (tối đa 1.000.000.000.000)")
    return int(s)
# ---------- SQLite ----------
class KhoDuLieu:
    def __init__(self, duong_dan=DB_FILE):
        self.conn = sqlite3.connect(duong_dan)
        with self.conn:
            self.conn.execute(
                """CREATE TABLE IF NOT EXISTS chitieu (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ngay TEXT NOT NULL, danh_muc TEXT NOT NULL,
                    mo_ta TEXT DEFAULT '', so_tien INTEGER NOT NULL CHECK (so_tien > 0))""")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_chitieu_ngay ON chitieu(ngay)")
    def _chay(self, lenh, tham_so=()):
        with self.conn:  # tự commit, lỗi thì tự rollback
            return self.conn.execute(lenh, tham_so).fetchall()
    @staticmethod
    def _loc(ky):
        """Điều kiện lọc theo tiền tố ngày bằng khoảng [ky, ky+1) thay cho LIKE.
        Không bị ký tự đại diện % và _ làm sai kết quả, và tận dụng được chỉ mục.
        """
        if not ky:
            return "", ()
        return " WHERE ngay >= ? AND ngay < ?", (ky, ky[:-1] + chr(ord(ky[-1]) + 1))
    def danh_sach(self, ky=""):
        w, p = self._loc(ky)
        return self._chay("SELECT id, ngay, danh_muc, mo_ta, so_tien FROM chitieu" + w
                          + " ORDER BY ngay DESC, id DESC", p)
    def tong(self, ky=""):
        w, p = self._loc(ky)
        return self._chay("SELECT COALESCE(SUM(so_tien), 0) FROM chitieu" + w, p)[0][0]
    def theo_danh_muc(self, ky=""):
        w, p = self._loc(ky)
        return self._chay("SELECT danh_muc, SUM(so_tien) FROM chitieu" + w
                          + " GROUP BY danh_muc ORDER BY SUM(so_tien) DESC", p)
    def lay(self, id_):
        r = self._chay("SELECT ngay, danh_muc, mo_ta, so_tien FROM chitieu WHERE id=?", (id_,))
        return r[0] if r else None
    def them(self, ngay, danh_muc, mo_ta, so_tien):
        self._chay("INSERT INTO chitieu (ngay, danh_muc, mo_ta, so_tien) VALUES (?,?,?,?)",
                   (ngay, danh_muc, mo_ta, so_tien))
    def sua(self, id_, ngay, danh_muc, mo_ta, so_tien):
        self._chay("UPDATE chitieu SET ngay=?, danh_muc=?, mo_ta=?, so_tien=? WHERE id=?",
                   (ngay, danh_muc, mo_ta, so_tien, id_))
    def xoa(self, id_):
        self._chay("DELETE FROM chitieu WHERE id=?", (id_,))
    def dong(self):
        self.conn.close()
# ---------- Giao diện ----------
class UngDung:
    def __init__(self, kho):
        self.kho = kho
        self.ky = date.today().strftime("%Y-%m")  # kỳ đang xem ("" = tất cả)
        self.root = tk.Tk()
        self.root.title("Quản lý chi tiêu cá nhân")
        self.root.geometry("760x560")
        self.root.minsize(700, 480)
        self.root.protocol("WM_DELETE_WINDOW", self.thoat)
        self._dung_form()
        self._dung_bo_loc()
        self._dung_bang()
        self.tai_bang()
    # -- dựng giao diện --
    def _dung_form(self):
        f = tk.LabelFrame(self.root, text="Nhập khoản chi", padx=10, pady=10)
        f.pack(fill="x", padx=10, pady=8)
        tk.Label(f, text="Ngày (YYYY-MM-DD):").grid(row=0, column=0, sticky="w")
        self.e_ngay = tk.Entry(f, width=16)
        self.e_ngay.grid(row=0, column=1, padx=5, pady=3)
        self.dat_text(self.e_ngay, str(date.today()))
        tk.Label(f, text="Danh mục:").grid(row=0, column=2, sticky="w")
        self.cb_dm = ttk.Combobox(f, values=DANH_MUC, width=14, state="readonly")
        self.cb_dm.current(0)
        self.cb_dm.grid(row=0, column=3, padx=5)
        tk.Label(f, text="Mô tả:").grid(row=1, column=0, sticky="w")
        self.e_mota = tk.Entry(f, width=30)
        self.e_mota.grid(row=1, column=1, columnspan=2, sticky="w", padx=5, pady=3)
        tk.Label(f, text="Số tiền (VNĐ):").grid(row=1, column=2, sticky="e")
        self.e_tien = tk.Entry(f, width=16)
        self.e_tien.grid(row=1, column=3, padx=5)
        for o in (self.e_ngay, self.e_mota, self.e_tien):
            o.bind("<Return>", lambda _: self.them())  # Enter = Thêm
        bf = tk.Frame(f)
        bf.grid(row=2, column=0, columnspan=4, pady=6)
        for ten, lenh in [("Thêm", self.them), ("Sửa", self.sua), ("Xóa", self.xoa),
                          ("Làm mới ô nhập", self.lam_moi), ("Thống kê", self.thong_ke)]:
            tk.Button(bf, text=ten, width=12, command=lenh).pack(side="left", padx=4)
    def _dung_bo_loc(self):
        g = tk.LabelFrame(self.root, text="Xem chi tiêu", padx=10, pady=8)
        g.pack(fill="x", padx=10)
        self.cb_kieu = ttk.Combobox(g, values=[*KIEU_XEM, "Tất cả"], width=8, state="readonly")
        self.cb_kieu.current(1)  # mặc định xem theo "Tháng"
        self.cb_kieu.grid(row=0, column=0)
        self.cb_kieu.bind("<<ComboboxSelected>>", self.doi_kieu)
        self.e_loc = tk.Entry(g, width=14)
        self.e_loc.grid(row=0, column=1, padx=5)
        self.e_loc.bind("<Return>", lambda _: self.ap_dung_loc())
        self.dat_text(self.e_loc, self.ky)
        tk.Label(g, text="(vd: 2026-12-15 | 2026-12 | 2026)").grid(row=0, column=2)
        tk.Button(g, text="Xem", command=self.ap_dung_loc).grid(row=0, column=3, padx=6)
    def _dung_bang(self):
        cols = ("id", "ngay", "dm", "mota", "tien")
        kb = tk.Frame(self.root)
        kb.pack(fill="both", expand=True, padx=10, pady=8)
        self.tree = ttk.Treeview(kb, columns=cols, show="headings", height=12)
        for c, t, w in zip(cols, ["ID", "Ngày", "Danh mục", "Mô tả", "Số tiền"],
                           [40, 100, 110, 280, 110]):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="e" if c == "tien" else "w")
        sb = ttk.Scrollbar(kb, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.chon_dong)
        self.tree.bind("<Delete>", lambda _: self.xoa())

        self.lb_tong = tk.Label(self.root, font=("Arial", 13, "bold"), fg="red")
        self.lb_tong.pack(pady=(0, 8))
    # -- tiện ích --
    @staticmethod
    def dat_text(o, noi_dung):
        o.config(state="normal")  # Entry đang bị khóa sẽ bỏ qua insert/delete
        o.delete(0, tk.END)
        o.insert(0, noi_dung)
    def id_dang_chon(self, thong_bao):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Thông báo", thong_bao)
            return None
        return int(sel[0])  # iid của dòng chính là id trong CSDL
    def doc_o_nhap(self):
        """Trả về (ngày, danh mục, mô tả, tiền) đã chuẩn hóa, hoặc None nếu có lỗi."""
        try:
            return (chuan_hoa_ky("Ngày", self.e_ngay.get(), "Ngày phải đúng dạng YYYY-MM-DD"),
                    self.cb_dm.get(), self.e_mota.get().strip(), doc_so_tien(self.e_tien.get()))
        except LoiNhap as e:
            messagebox.showerror("Lỗi", str(e))
            return None
    # -- bộ lọc --
    def doi_kieu(self, _=None):
        """Đổi kiểu xem: tự điền ô lọc bằng kỳ hiện tại; 'Tất cả' thì khóa ô lọc."""
        kieu = self.cb_kieu.get()
        if kieu == "Tất cả":
            self.dat_text(self.e_loc, "")
            self.e_loc.config(state="disabled")
        else:
            _, do_dai, _ = KIEU_XEM[kieu]
            self.dat_text(self.e_loc, date.today().isoformat()[:do_dai])
        self.ap_dung_loc()
    def ap_dung_loc(self):
        kieu = self.cb_kieu.get()
        try:
            self.ky = "" if kieu == "Tất cả" else chuan_hoa_ky(kieu, self.e_loc.get())
        except LoiNhap as e:
            messagebox.showerror("Lỗi", str(e))
            return
        if kieu != "Tất cả":
            self.dat_text(self.e_loc, self.ky)  # hiện lại dạng đã chuẩn hóa
        self.tai_bang()
    # -- hiển thị --
    def tai_bang(self):
        self.tree.delete(*self.tree.get_children())
        for id_, ngay, dm, mota, tien in self.kho.danh_sach(self.ky):
            self.tree.insert("", "end", iid=str(id_), values=(id_, ngay, dm, mota, f"{tien:,}"))
        self.lb_tong.config(text=f"Tổng: {self.kho.tong(self.ky):,} VNĐ")
    def lam_moi(self):
        self.tree.selection_remove(self.tree.selection())
        self.dat_text(self.e_mota, "")
        self.dat_text(self.e_tien, "")
    def chon_dong(self, _=None):
        sel = self.tree.selection()
        if sel:
            dong = self.kho.lay(int(sel[0]))  # đọc từ CSDL: giữ nguyên dữ liệu gốc
            if dong:
                ngay, dm, mota, tien = dong
                self.dat_text(self.e_ngay, ngay)
                self.cb_dm.set(dm)
                self.dat_text(self.e_mota, mota)
                self.dat_text(self.e_tien, str(tien))
    # -- thao tác dữ liệu --
    def them(self):
        d = self.doc_o_nhap()
        if d:
            self.kho.them(*d)
            self.lam_moi()
            self.tai_bang()
    def sua(self):
        id_ = self.id_dang_chon("Hãy chọn 1 dòng trong bảng để sửa")
        if id_ is None:
            return
        d = self.doc_o_nhap()
        if d:
            self.kho.sua(id_, *d)
            self.lam_moi()
            self.tai_bang()
    def xoa(self):
        id_ = self.id_dang_chon("Hãy chọn 1 dòng để xóa")
        if id_ is not None and messagebox.askyesno("Xác nhận", "Bạn chắc chắn muốn xóa?"):
            self.kho.xoa(id_)
            self.lam_moi()
            self.tai_bang()
    def thong_ke(self):
        rows = self.kho.theo_danh_muc(self.ky)
        if not rows:
            return messagebox.showinfo("Thống kê", "Chưa có khoản chi nào trong kỳ đang xem.")
        tong = sum(t for _, t in rows)
        dong = [f"{dm}: {t:,} VNĐ ({t * 100 / tong:.1f}%)" for dm, t in rows]
        messagebox.showinfo("Thống kê theo danh mục",
                            "\n".join(dong) + f"\n\nTổng: {tong:,} VNĐ")
    def thoat(self):
        self.kho.dong()
        self.root.destroy()
    def chay(self):
        self.root.mainloop()
def main():
    UngDung(KhoDuLieu()).chay()
if __name__ == "__main__":
    main()