from datetime import date
from typing import Any, ClassVar, Self
from django.contrib.auth.hashers import check_password, make_password
from django.db import models


# ==================== LỚP CHA TRỪU TƯỢNG (ABSTRACTION & INHERITANCE) ====================
class BaseQLCHModel(models.Model):
    """Lớp cơ sở trừu tượng cho toàn bộ thực thể nghiệp vụ trong ứng dụng QLCH."""

    objects: ClassVar[models.Manager[Any]]

    class Meta:
        abstract = True
        managed = False

    def lay_ma_dinh_danh(self) -> str:
        """Trả về mã định danh dạng chuỗi của bản ghi (có thể ghi đè đa hình)."""
        return str(self.pk)

    def mo_ta_ngan(self) -> str:
        """Phương thức đa hình mô tả ngắn bản ghi, lớp con bắt buộc triển khai."""
        raise NotImplementedError('Lớp con kế thừa BaseQLCHModel phải cài đặt mo_ta_ngan()')

    @classmethod
    def co_ton_tai(cls, pk) -> bool:
        return cls.objects.filter(pk=pk).exists()

    @classmethod
    def tim_theo_ma(cls, pk) -> Self | None:
        return cls.objects.filter(pk=pk).first()

    def __str__(self) -> str:
        return self.mo_ta_ngan()


class Nguoi(BaseQLCHModel):
    """Lớp cha trừu tượng gom các thuộc tính và hành vi chung của Khách hàng & Nhân viên."""

    hoten = models.CharField(db_column='HOTEN', max_length=40, blank=True, null=True)
    sodt = models.CharField(db_column='SODT', max_length=20, blank=True, null=True)

    class Meta(BaseQLCHModel.Meta):
        abstract = True

    def ten_hien_thi(self) -> str:
        return (self.hoten or '').strip() or 'Chưa cập nhật'

    def so_dien_thoai_hop_le(self) -> bool:
        so_sach = (self.sodt or '').strip()
        return so_sach.isdigit() and 8 <= len(so_sach) <= 15

    def lay_vai_tro_nghiep_vu(self) -> str:
        raise NotImplementedError('Lớp con kế thừa Nguoi phải cài đặt lay_vai_tro_nghiep_vu()')

    def mo_ta_ngan(self) -> str:
        return f'{self.lay_ma_dinh_danh()} - {self.hoten}'


# ==================== CÁC BẢNG CSDL QUẢN LÝ BÁN HÀNG ====================
class Khachhang(Nguoi):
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

    def tinh_tuoi(self, ngay_tham_chieu: date | None = None) -> int | None:
        if not self.ngsinh:
            return None
        hom_nay = ngay_tham_chieu or date.today()
        chua_den_sinh_nhat = (hom_nay.month, hom_nay.day) < (self.ngsinh.month, self.ngsinh.day)
        return hom_nay.year - self.ngsinh.year - int(chua_den_sinh_nhat)

    def la_khach_hang_vip(self, nguong_vnd: int = 1_000_000) -> bool:
        return (self.doanhso or 0) >= nguong_vnd

    def cong_doanh_so(self, so_tien: int, luu: bool = True) -> int:
        if so_tien < 0:
            raise ValueError('Số tiền cộng vào doanh số không được âm')
        self.doanhso = (self.doanhso or 0) + so_tien
        if luu:
            self.save(update_fields=['doanhso'])
        return self.doanhso

    def tinh_tong_chi_tieu(self) -> int:
        return sum(
            tri_gia or 0
            for tri_gia in Hoadon.objects.filter(makh=self.makh).values_list('trigia', flat=True)
        )


class Nhanvien(Nguoi):
    manv = models.CharField(db_column='MANV', primary_key=True, max_length=4)
    ngvl = models.DateField(db_column='NGVL', blank=True, null=True)

    class Meta(Nguoi.Meta):
        managed = False
        db_table = 'NHANVIEN'

    def lay_vai_tro_nghiep_vu(self) -> str:
        return 'Nhân viên'

    def tinh_tham_nien_nam(self, ngay_tham_chieu: date | None = None) -> int | None:
        if not self.ngvl:
            return None
        hom_nay = ngay_tham_chieu or date.today()
        chua_du_nam = (hom_nay.month, hom_nay.day) < (self.ngvl.month, self.ngvl.day)
        return max(0, hom_nay.year - self.ngvl.year - int(chua_du_nam))

    def dem_so_hoa_don_da_lap(self) -> int:
        return Hoadon.objects.filter(manv=self.manv).count()


class Sanpham(BaseQLCHModel):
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
        return (self.gia or 0) > 0

    def tinh_thanh_tien(self, so_luong: int) -> int:
        if so_luong < 0:
            raise ValueError('Số lượng sản phẩm không được âm')
        return (self.gia or 0) * so_luong

    def dinh_dang_gia_vnd(self) -> str:
        return f'{(self.gia or 0):,} VNĐ'.replace(',', '.')


class Hoadon(BaseQLCHModel):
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
        return bool(ma_khach_hang and self.makh == ma_khach_hang)

    def lay_danh_sach_cthd(self):
        return Cthd.objects.filter(sohd=self.sohd)

    def tinh_lai_trigia(self, luu: bool = True) -> int:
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
        return f'{(self.trigia or 0):,} VNĐ'.replace(',', '.')


class Cthd(BaseQLCHModel):
    sohd = models.CharField(db_column='SOHD', primary_key=True, max_length=4)
    masp = models.CharField(db_column='MASP', max_length=4, blank=True, null=True)
    sl = models.IntegerField(db_column='SL', blank=True, null=True)

    class Meta(BaseQLCHModel.Meta):
        managed = False
        db_table = 'CTHD'

    def lay_ma_dinh_danh(self) -> str:
        return f'{self.sohd}-{self.masp}'

    def mo_ta_ngan(self) -> str:
        return f'{self.sohd} - {self.masp} (SL: {self.sl})'

    @classmethod
    def tim_theo_khoa_kep(cls, sohd: str, masp: str):
        return cls.objects.filter(sohd=sohd, masp=masp).first()

    @classmethod
    def ton_tai_khoa_kep(cls, sohd: str, masp: str) -> bool:
        return cls.objects.filter(sohd=sohd, masp=masp).exists()

    def cap_nhat_so_luong(self, so_luong_moi: int) -> int:
        if so_luong_moi < 1:
            raise ValueError('Số lượng phải lớn hơn hoặc bằng 1')
        Cthd.objects.filter(sohd=self.sohd, masp=self.masp).update(sl=so_luong_moi)
        self.sl = so_luong_moi
        return self.sl

    def xoa_dong(self) -> int:
        so_ban_ghi, _ = Cthd.objects.filter(sohd=self.sohd, masp=self.masp).delete()
        return so_ban_ghi

    def tinh_thanh_tien(self, san_pham: Sanpham | None = None) -> int | None:
        doi_tuong_sp = san_pham or Sanpham.tim_theo_ma(self.masp)
        if not doi_tuong_sp:
            return None
        return doi_tuong_sp.tinh_thanh_tien(self.sl or 0)


# ==================== BẢNG NGOÀI: TÀI KHOẢN ====================
class Taikhoan(BaseQLCHModel):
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
        if not isinstance(mat_khau_tho, str) or len(mat_khau_tho) < 8:
            raise ValueError('Mật khẩu phải có ít nhất 8 ký tự')
        self.matkhau = make_password(mat_khau_tho)

    def kiem_tra_mat_khau(self, mat_khau_tho: str) -> bool:
        if not isinstance(mat_khau_tho, str):
            return False
        return check_password(mat_khau_tho, self.matkhau)

    def la_admin(self) -> bool:
        return (self.vaitro or '').strip().upper() == self.VAI_TRO_ADMIN

    def dang_hoat_dong(self) -> bool:
        return bool(self.trangthai)

    def khoa_tai_khoan(self, luu: bool = True) -> None:
        self.trangthai = False
        if luu:
            self.save(update_fields=['trangthai'])

    def mo_khoa_tai_khoan(self, luu: bool = True) -> None:
        self.trangthai = True
        if luu:
            self.save(update_fields=['trangthai'])
