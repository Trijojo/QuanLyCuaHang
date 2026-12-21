"""
Tầng 1 (Model Layer) - Ánh xạ ORM 6 bảng SQLite QLBH (managed=False) theo kiến trúc OOP:
- Trừu tượng & Kế thừa: BaseQLCHModel(abstract) -> Nguoi(abstract) -> Khachhang, Nhanvien;
  Sanpham, Hoadon, Cthd, Taikhoan kế thừa trực tiếp BaseQLCHModel.
- Đa hình: mo_ta_ngan(), lay_ma_dinh_danh(), lay_vai_tro_nghiep_vu().
- Đóng gói: tích hợp sẵn các phương thức nghiệp vụ ngay trên từng Model.
"""

from datetime import date
from typing import Any, ClassVar, Self
from django.contrib.auth.hashers import check_password, make_password
from django.db import models


# ==================== LỚP CHA TRỪU TƯỢNG (ABSTRACTION & INHERITANCE) ====================
class BaseQLCHModel(models.Model):
    """Lớp cơ sở trừu tượng cho toàn bộ thực thể nghiệp vụ trong ứng dụng QLCH."""

    # Gợi ý kiểu cho IDE/type-checker vì lớp abstract không khởi tạo bảng trực tiếp
    objects: ClassVar[models.Manager[Any]]

    class Meta:
        abstract = True
        managed = False  # Không thay đổi schema sẵn có trong db.sqlite3

    def lay_ma_dinh_danh(self) -> str:
        """Trả về mã định danh dạng chuỗi của bản ghi (Cthd ghi đè đa hình theo khóa kép)."""
        return str(self.pk)

    def mo_ta_ngan(self) -> str:
        """Phương thức đa hình mô tả ngắn bản ghi, lớp con bắt buộc triển khai."""
        raise NotImplementedError('Lớp con kế thừa BaseQLCHModel phải cài đặt mo_ta_ngan()')

    @classmethod
    def co_ton_tai(cls, pk) -> bool:
        """Kiểm tra bản ghi có tồn tại theo khóa chính hay không."""
        return cls.objects.filter(pk=pk).exists()

    @classmethod
    def tim_theo_ma(cls, pk) -> Self | None:
        """Tìm nhanh 1 bản ghi theo khóa chính, trả None nếu không thấy."""
        return cls.objects.filter(pk=pk).first()

    def __str__(self) -> str:
        """Ủy quyền hiển thị chuỗi về mo_ta_ngan() (Template Method ở tầng Model)."""
        return self.mo_ta_ngan()


class Nguoi(BaseQLCHModel):
    """Lớp cha trừu tượng gom các thuộc tính (HOTEN, SODT) và hành vi chung của Khách hàng & Nhân viên."""

    hoten = models.CharField(db_column='HOTEN', max_length=40, blank=True, null=True)
    sodt = models.CharField(db_column='SODT', max_length=20, blank=True, null=True)

    class Meta(BaseQLCHModel.Meta):
        abstract = True

    def ten_hien_thi(self) -> str:
        """Trả họ tên đã loại bỏ khoảng trắng thừa, hoặc nhãn mặc định nếu trống."""
        return (self.hoten or '').strip() or 'Chưa cập nhật'

    def so_dien_thoai_hop_le(self) -> bool:
        """Kiểm tra số điện thoại chỉ gồm chữ số và dài từ 8 đến 15 ký tự."""
        so_sach = (self.sodt or '').strip()
        return so_sach.isdigit() and 8 <= len(so_sach) <= 15

    def lay_vai_tro_nghiep_vu(self) -> str:
        """Phương thức đa hình trả tên vai trò nghiệp vụ (Khách hàng / Nhân viên)."""
        raise NotImplementedError('Lớp con kế thừa Nguoi phải cài đặt lay_vai_tro_nghiep_vu()')

    def mo_ta_ngan(self) -> str:
        """Hiển thị chuẩn '<MÃ> - <HỌ TÊN>' dùng chung cho cả Khachhang và Nhanvien."""
        return f'{self.lay_ma_dinh_danh()} - {self.hoten}'


# ==================== CÁC BẢNG CSDL QUẢN LÝ BÁN HÀNG ====================
class Khachhang(Nguoi):
    """Thực thể Khách hàng (bảng KHACHHANG), kế thừa HOTEN và SODT từ Nguoi."""

    makh = models.CharField(db_column='MAKH', primary_key=True, max_length=4)
    dchi = models.CharField(db_column='DCHI', max_length=50, blank=True, null=True)
    ngsinh = models.DateField(db_column='NGSINH', blank=True, null=True)
    doanhso = models.IntegerField(db_column='DOANHSO', blank=True, null=True, default=0)
    ngdk = models.DateField(db_column='NGDK', blank=True, null=True)

    class Meta(Nguoi.Meta):
        managed = False
        db_table = 'KHACHHANG'

    def lay_vai_tro_nghiep_vu(self) -> str:
        return 'Khách hàng'

    def la_cua_nguoi_dung(self, ma_khach_hang: str | None) -> bool:
        """Kiểm tra bản ghi khách hàng này có trùng với mã khách hàng của người dùng không."""
        return bool(ma_khach_hang and self.makh == ma_khach_hang)

    def tinh_tuoi(self, ngay_tham_chieu: date | None = None) -> int | None:
        """Tính tuổi hiện tại của khách hàng dựa trên ngày sinh (NGSINH)."""
        if not self.ngsinh:
            return None
        hom_nay = ngay_tham_chieu or date.today()
        chua_den_sinh_nhat = (hom_nay.month, hom_nay.day) < (self.ngsinh.month, self.ngsinh.day)
        return hom_nay.year - self.ngsinh.year - int(chua_den_sinh_nhat)

    def la_khach_hang_vip(self, nguong_vnd: int = 1_000_000) -> bool:
        """Xác định khách hàng VIP khi doanh số tích lũy đạt ngưỡng VNĐ."""
        return (self.doanhso or 0) >= nguong_vnd

    def cong_doanh_so(self, so_tien: int, luu: bool = True) -> int:
        """Cộng thêm số tiền hợp lệ (>= 0) vào doanh số và tùy chọn lưu xuống CSDL."""
        if so_tien < 0:
            raise ValueError('Số tiền cộng vào doanh số không được âm')
        self.doanhso = (self.doanhso or 0) + so_tien
        if luu:
            self.save(update_fields=['doanhso'])
        return self.doanhso

    def tinh_tong_chi_tieu(self) -> int:
        """Tính tổng trị giá (VNĐ) của toàn bộ hóa đơn thuộc khách hàng này."""
        return sum(
            tri_gia or 0
            for tri_gia in Hoadon.objects.filter(makh=self.makh).values_list('trigia', flat=True)
        )


class Nhanvien(Nguoi):
    """Thực thể Nhân viên (bảng NHANVIEN), kế thừa HOTEN và SODT từ Nguoi."""

    manv = models.CharField(db_column='MANV', primary_key=True, max_length=4)
    ngvl = models.DateField(db_column='NGVL', blank=True, null=True)

    class Meta(Nguoi.Meta):
        managed = False
        db_table = 'NHANVIEN'

    def lay_vai_tro_nghiep_vu(self) -> str:
        return 'Nhân viên'

    def tinh_tham_nien_nam(self, ngay_tham_chieu: date | None = None) -> int | None:
        """Tính số năm thâm niên kể từ ngày vào làm (NGVL)."""
        if not self.ngvl:
            return None
        hom_nay = ngay_tham_chieu or date.today()
        chua_du_nam = (hom_nay.month, hom_nay.day) < (self.ngvl.month, self.ngvl.day)
        return max(0, hom_nay.year - self.ngvl.year - int(chua_du_nam))

    def dem_so_hoa_don_da_lap(self) -> int:
        """Đếm tổng số hóa đơn mà nhân viên này phụ trách lập."""
        return Hoadon.objects.filter(manv=self.manv).count()


class Sanpham(BaseQLCHModel):
    """Thực thể Sản phẩm (bảng SANPHAM), đơn giá tính bằng VNĐ."""

    masp = models.CharField(db_column='MASP', primary_key=True, max_length=4)
    tensp = models.CharField(db_column='TENSP', max_length=40)
    dvt = models.CharField(db_column='DVT', max_length=20)
    nuocsx = models.CharField(db_column='NUOCSX', max_length=40)
    gia = models.IntegerField(db_column='GIA')

    class Meta(BaseQLCHModel.Meta):
        managed = False
        db_table = 'SANPHAM'

    def mo_ta_ngan(self) -> str:
        return f'{self.masp} - {self.tensp}'

    def co_gia_hop_le(self) -> bool:
        """Kiểm tra đơn giá sản phẩm phải lớn hơn 0."""
        return (self.gia or 0) > 0

    def tinh_thanh_tien(self, so_luong: int) -> int:
        """Tính thành tiền (đơn giá × số lượng) cho một dòng hàng."""
        if so_luong < 0:
            raise ValueError('Số lượng sản phẩm không được âm')
        return (self.gia or 0) * so_luong

    def dinh_dang_gia_vnd(self) -> str:
        """Định dạng đơn giá hiển thị theo chuẩn tiền tệ Việt Nam (vd: 3.000 VNĐ)."""
        return f'{(self.gia or 0):,} VNĐ'.replace(',', '.')


class Hoadon(BaseQLCHModel):
    """Thực thể Hóa đơn bán hàng (bảng HOADON), liên kết logic với KHACHHANG, NHANVIEN và CTHD."""

    sohd = models.CharField(db_column='SOHD', primary_key=True, max_length=4)
    nghd = models.DateField(db_column='NGHD', blank=True, null=True)
    makh = models.CharField(db_column='MAKH', max_length=4, blank=True, null=True)
    manv = models.CharField(db_column='MANV', max_length=4, blank=True, null=True)
    trigia = models.IntegerField(db_column='TRIGIA', blank=True, null=True)

    class Meta(BaseQLCHModel.Meta):
        managed = False
        db_table = 'HOADON'

    def mo_ta_ngan(self) -> str:
        return str(self.sohd)

    def thuoc_ve_khach_hang(self, ma_khach_hang: str | None) -> bool:
        """Kiểm tra hóa đơn có thuộc về mã khách hàng chỉ định hay không (dùng cho phân quyền)."""
        return bool(ma_khach_hang and self.makh == ma_khach_hang)

    def lay_danh_sach_cthd(self):
        """Lấy QuerySet toàn bộ các dòng chi tiết (CTHD) thuộc hóa đơn này."""
        return Cthd.objects.filter(sohd=self.sohd)

    def tinh_lai_trigia(self, luu: bool = True) -> int:
        """
        Tính lại tổng trị giá hóa đơn từ toàn bộ dòng CTHD hiện có và đơn giá bảng SANPHAM.
        Nếu luu=True sẽ đồng bộ trực tiếp cột TRIGIA trong bảng HOADON.
        """
        cac_dong_cthd: list[Cthd] = list(self.lay_danh_sach_cthd())
        if not cac_dong_cthd:
            tong_tien = 0
        else:
            cac_san_pham: list[Sanpham] = list(
                Sanpham.objects.filter(masp__in=[dong.masp for dong in cac_dong_cthd])
            )
            bang_san_pham: dict[str, Sanpham] = {
                san_pham.masp: san_pham
                for san_pham in cac_san_pham
            }
            tong_tien = sum(
                bang_san_pham[dong.masp].tinh_thanh_tien(dong.sl or 0)
                for dong in cac_dong_cthd
                if dong.masp in bang_san_pham
            )
        self.trigia = tong_tien
        if luu:
            Hoadon.objects.filter(pk=self.sohd).update(trigia=tong_tien)
        return tong_tien

    def dinh_dang_trigia_vnd(self) -> str:
        """Định dạng tổng trị giá hóa đơn theo chuẩn VNĐ."""
        return f'{(self.trigia or 0):,} VNĐ'.replace(',', '.')


class Cthd(BaseQLCHModel):
    """
    Thực thể Chi tiết hóa đơn (bảng CTHD) mang khóa kép logic (SOHD, MASP).
    Lưu ý: Do bảng SQLite gốc không có cột id và Django gán primary_key=True lên SOHD,
    mọi thao tác sửa/xóa 1 dòng PHẢI lọc theo cả (sohd, masp) qua cap_nhat_so_luong() / xoa_dong().
    """

    sohd = models.CharField(db_column='SOHD', primary_key=True, max_length=4)
    masp = models.CharField(db_column='MASP', max_length=4, blank=True, null=True)
    sl = models.IntegerField(db_column='SL', blank=True, null=True)

    class Meta(BaseQLCHModel.Meta):
        managed = False
        db_table = 'CTHD'

    def lay_ma_dinh_danh(self) -> str:
        """Ghi đè đa hình trả mã định danh khóa kép '<SOHD>-<MASP>'."""
        return f'{self.sohd}-{self.masp}'

    def mo_ta_ngan(self) -> str:
        return f'{self.sohd} - {self.masp} (SL: {self.sl})'

    @classmethod
    def tim_theo_khoa_kep(cls, sohd: str, masp: str):
        """Truy vấn chính xác 1 dòng CTHD theo cặp khóa kép (SOHD, MASP)."""
        return cls.objects.filter(sohd=sohd, masp=masp).first()

    @classmethod
    def ton_tai_khoa_kep(cls, sohd: str, masp: str) -> bool:
        """Kiểm tra cặp (SOHD, MASP) đã tồn tại trong bảng CTHD hay chưa."""
        return cls.objects.filter(sohd=sohd, masp=masp).exists()

    def cap_nhat_so_luong(self, so_luong_moi: int) -> int:
        """Cập nhật an toàn cột SL cho đúng 1 dòng (SOHD, MASP) thay vì gọi save()."""
        if so_luong_moi < 1:
            raise ValueError('Số lượng phải lớn hơn hoặc bằng 1')
        Cthd.objects.filter(sohd=self.sohd, masp=self.masp).update(sl=so_luong_moi)
        self.sl = so_luong_moi
        return self.sl

    def xoa_dong(self) -> int:
        """Xóa an toàn đúng 1 dòng theo cặp khóa kép (SOHD, MASP) thay vì gọi delete()."""
        so_ban_ghi, _ = Cthd.objects.filter(sohd=self.sohd, masp=self.masp).delete()
        return so_ban_ghi

    def tinh_thanh_tien(self, san_pham: Sanpham | None = None) -> int | None:
        """Tính thành tiền của dòng CTHD hiện tại dựa trên đơn giá sản phẩm."""
        doi_tuong_sp = san_pham or Sanpham.tim_theo_ma(self.masp)
        if not doi_tuong_sp:
            return None
        return doi_tuong_sp.tinh_thanh_tien(self.sl or 0)


# ==================== BẢNG NGOÀI: TÀI KHOẢN ====================
class Taikhoan(BaseQLCHModel):
    """Thực thể Tài khoản đăng nhập API (bảng TAIKHOAN), hỗ trợ phân vai ADMIN / USER và liên kết MAKH."""

    VAI_TRO_ADMIN = 'ADMIN'
    VAI_TRO_USER = 'USER'
    CAC_VAI_TRO_HOP_LE = (VAI_TRO_ADMIN, VAI_TRO_USER)

    matk = models.AutoField(db_column='MATK', primary_key=True)
    makh = models.ForeignKey(Khachhang, on_delete=models.DO_NOTHING, db_column='MAKH', blank=True, null=True)
    tendn = models.CharField(db_column='TENDN', max_length=50, unique=True)
    matkhau = models.CharField(db_column='MATKHAU', max_length=255)
    vaitro = models.CharField(db_column='VAITRO', max_length=10, default=VAI_TRO_USER)
    trangthai = models.BooleanField(db_column='TRANGTHAI', default=True)

    class Meta(BaseQLCHModel.Meta):
        managed = False
        db_table = 'TAIKHOAN'

    def mo_ta_ngan(self) -> str:
        return f'{self.tendn} ({self.vaitro})'

    def dat_mat_khau(self, mat_khau_tho: str) -> None:
        """Đóng gói nghiệp vụ kiểm tra độ dài (>= 8 ký tự) và băm mật khẩu bằng PBKDF2."""
        if not isinstance(mat_khau_tho, str) or len(mat_khau_tho) < 8:
            raise ValueError('Mật khẩu phải có ít nhất 8 ký tự')
        self.matkhau = make_password(mat_khau_tho)

    def kiem_tra_mat_khau(self, mat_khau_tho: str) -> bool:
        """Đối chiếu mật khẩu thô người dùng nhập với chuỗi hash lưu trong CSDL."""
        if not isinstance(mat_khau_tho, str):
            return False
        return check_password(mat_khau_tho, self.matkhau)

    def la_admin(self) -> bool:
        """Kiểm tra tài khoản có mang vai trò ADMIN hay không."""
        return (self.vaitro or '').strip().upper() == self.VAI_TRO_ADMIN

    def dang_hoat_dong(self) -> bool:
        """Trả True nếu tài khoản đang mở (TRANGTHAI=1), False nếu đã bị khóa."""
        return bool(self.trangthai)

    def da_co_khach_hang(self) -> bool:
        """Kiểm tra tài khoản đã được gắn với một mã khách hàng (MAKH) hay chưa."""
        return self.makh_id is not None

    def khoa_tai_khoan(self, luu: bool = True) -> None:
        """Khóa tài khoản (lập tức chặn đăng nhập mới và vô hiệu Bearer Token hiện hành)."""
        self.trangthai = False
        if luu:
            self.save(update_fields=['trangthai'])

    def mo_khoa_tai_khoan(self, luu: bool = True) -> None:
        """Mở khóa lại tài khoản để cho phép đăng nhập và gọi API."""
        self.trangthai = True
        if luu:
            self.save(update_fields=['trangthai'])
