from datetime import date
from django.core import signing
from django.db import IntegrityError, transaction
from rest_framework import status

from .authentication import NguoiDungCoSo, TaikhoanAuthentication
from .models import Cthd, Hoadon, Khachhang, Nhanvien, Sanpham, Taikhoan
from .serializers import HoadonSerializer


# ==================== NGOẠI LỆ NGHIỆP VỤ (DOMAIN EXCEPTIONS) ====================
class LoiNghiepVu(Exception):
    """Ngoại lệ cơ sở cho các lỗi nghiệp vụ ở tầng Service."""

    ma_trang_thai_mac_dinh: int = status.HTTP_400_BAD_REQUEST

    def __init__(
        self,
        thong_bao: str,
        ma_trang_thai: int | None = None,
        du_lieu_bo_sung: dict | None = None,
    ):
        super().__init__(thong_bao)
        self._thong_bao = thong_bao
        self._ma_trang_thai = ma_trang_thai or self.ma_trang_thai_mac_dinh
        self._du_lieu_bo_sung = dict(du_lieu_bo_sung) if du_lieu_bo_sung else {}

    @property
    def thong_bao(self) -> str:
        return self._thong_bao

    @property
    def ma_trang_thai(self) -> int:
        return self._ma_trang_thai

    def to_dict(self) -> dict:
        ket_qua = {'error': self._thong_bao}
        ket_qua.update(self._du_lieu_bo_sung)
        return ket_qua


class LoiDuLieuKhongHopLe(LoiNghiepVu):
    ma_trang_thai_mac_dinh = status.HTTP_400_BAD_REQUEST


class LoiXacThuc(LoiNghiepVu):
    ma_trang_thai_mac_dinh = status.HTTP_401_UNAUTHORIZED


class LoiKhongCoQuyen(LoiNghiepVu):
    ma_trang_thai_mac_dinh = status.HTTP_403_FORBIDDEN


class LoiKhongTimThay(LoiNghiepVu):
    ma_trang_thai_mac_dinh = status.HTTP_404_NOT_FOUND


# ==================== LỚP CHA SERVICE ====================
class BaseService:
    """Lớp cơ sở cho các Service nghiệp vụ (Service Pattern)."""

    @staticmethod
    def _chuan_hoa_ma(gia_tri: str | None) -> str | None:
        return (gia_tri or '').strip() or None


# ==================== SERVICE HÓA ĐƠN & CTHD ====================
class HoaDonService(BaseService):
    """Đóng gói toàn bộ nghiệp vụ lập/cập nhật/xóa hóa đơn và đồng bộ CTHD-TRIGIA."""

    SO_HOA_DON_MAC_DINH = 1001
    DO_DAI_SOHD_TOI_DA = 4

    def tao_so_hoa_don_moi(self) -> str:
        so_hien_tai = [
            int(so.strip())
            for so in Hoadon.objects.values_list('sohd', flat=True)
            if so and so.strip().isdigit()
        ]
        so_tiep_theo = (max(so_hien_tai) + 1) if so_hien_tai else self.SO_HOA_DON_MAC_DINH
        so_hoa_don_moi = str(so_tiep_theo)
        if len(so_hoa_don_moi) > self.DO_DAI_SOHD_TOI_DA:
            raise LoiDuLieuKhongHopLe('Số hóa đơn đã vượt quá giới hạn 4 ký tự (9999)')
        return so_hoa_don_moi

    def tinh_lai_tri_gia_hoa_don(self, sohd: str) -> int:
        hoa_don = Hoadon.tim_theo_ma(sohd)
        if not hoa_don:
            return 0
        return hoa_don.tinh_lai_trigia(luu=True)

    def gop_va_kiem_tra_san_pham(
        self, danh_sach_nhap: list[dict]
    ) -> tuple[dict[str, int], dict[str, Sanpham]]:
        gop_so_luong: dict[str, int] = {}
        for dong in danh_sach_nhap:
            masp = (dong.get('masp') or '').strip()
            if not masp:
                raise LoiDuLieuKhongHopLe('Mã sản phẩm không được để trống')
            gop_so_luong[masp] = gop_so_luong.get(masp, 0) + dong['sl']

        cac_san_pham: list[Sanpham] = list(Sanpham.objects.filter(masp__in=gop_so_luong.keys()))
        bang_san_pham: dict[str, Sanpham] = {
            san_pham.masp: san_pham
            for san_pham in cac_san_pham
        }
        ma_khong_ton_tai = [masp for masp in gop_so_luong if masp not in bang_san_pham]
        if ma_khong_ton_tai:
            raise LoiDuLieuKhongHopLe(
                'Sản phẩm không tồn tại',
                du_lieu_bo_sung={'masp_khong_hop_le': ma_khong_ton_tai},
            )
        return gop_so_luong, bang_san_pham

    def tao_du_lieu_hoa_don(self, hoa_don: Hoadon) -> dict:
        cac_dong_cthd: list[Cthd] = list(hoa_don.lay_danh_sach_cthd())
        cac_san_pham: list[Sanpham] = list(
            Sanpham.objects.filter(masp__in=[dong.masp for dong in cac_dong_cthd])
        )
        bang_san_pham: dict[str, Sanpham] = {
            san_pham.masp: san_pham
            for san_pham in cac_san_pham
        }
        ket_qua: dict = dict(HoadonSerializer(hoa_don).data)
        ket_qua['cthd'] = [
            {
                'sohd': dong.sohd,
                'masp': dong.masp,
                'tensp': bang_san_pham[dong.masp].tensp if dong.masp in bang_san_pham else None,
                'gia': bang_san_pham[dong.masp].gia if dong.masp in bang_san_pham else None,
                'sl': dong.sl,
                'thanh_tien': (
                    bang_san_pham[dong.masp].tinh_thanh_tien(dong.sl or 0)
                    if dong.masp in bang_san_pham
                    else None
                ),
            }
            for dong in cac_dong_cthd
        ]
        return ket_qua

    def lay_danh_sach_hoa_don(self, nguoi_dung: NguoiDungCoSo):
        queryset = Hoadon.objects.all()
        if isinstance(nguoi_dung, NguoiDungCoSo):
            return nguoi_dung.loc_danh_sach_hoa_don(queryset)
        return queryset.none()

    def lap_hoa_don(self, du_lieu_hop_le: dict, nguoi_dung: NguoiDungCoSo) -> dict:
        ma_khach_hang_nhap = self._chuan_hoa_ma(du_lieu_hop_le.get('makh'))
        if not nguoi_dung.co_quyen_lap_hoa_don_cho(ma_khach_hang_nhap):
            raise LoiKhongCoQuyen('Tài khoản USER không được lập hóa đơn cho mã khách hàng khác')

        makh = nguoi_dung.xac_dinh_makh_lap_hoa_don(ma_khach_hang_nhap)
        manv = self._chuan_hoa_ma(du_lieu_hop_le.get('manv'))
        nghd = du_lieu_hop_le.get('nghd') or date.today()

        if makh and not Khachhang.co_ton_tai(makh):
            raise LoiDuLieuKhongHopLe(f'Mã khách hàng {makh} không tồn tại')
        if manv and not Nhanvien.co_ton_tai(manv):
            raise LoiDuLieuKhongHopLe(f'Mã nhân viên {manv} không tồn tại')

        gop_so_luong, bang_san_pham = self.gop_va_kiem_tra_san_pham(du_lieu_hop_le['cthd'])
        trigia = sum(
            bang_san_pham[masp].tinh_thanh_tien(sl)
            for masp, sl in gop_so_luong.items()
        )

        with transaction.atomic():
            so_hoa_don_moi = self.tao_so_hoa_don_moi()
            hoa_don = Hoadon.objects.create(
                sohd=so_hoa_don_moi,
                nghd=nghd,
                makh=makh,
                manv=manv,
                trigia=trigia,
            )
            Cthd.objects.bulk_create([
                Cthd(sohd=so_hoa_don_moi, masp=masp, sl=sl)
                for masp, sl in gop_so_luong.items()
            ])

        return self.tao_du_lieu_hoa_don(hoa_don)

    def cap_nhat_hoa_don(
        self, hoa_don: Hoadon, du_lieu_hop_le: dict, nguoi_dung: NguoiDungCoSo
    ) -> dict:
        if not nguoi_dung.co_quyen_sua_xoa_hoa_don():
            raise LoiKhongCoQuyen('Chỉ ADMIN mới có quyền sửa hoặc xóa hóa đơn')

        makh_moi = hoa_don.makh
        manv_moi = hoa_don.manv
        nghd_moi = hoa_don.nghd

        if 'makh' in du_lieu_hop_le:
            makh_moi = self._chuan_hoa_ma(du_lieu_hop_le.get('makh'))
            if makh_moi and not Khachhang.co_ton_tai(makh_moi):
                raise LoiDuLieuKhongHopLe(f'Mã khách hàng {makh_moi} không tồn tại')

        if 'manv' in du_lieu_hop_le:
            manv_moi = self._chuan_hoa_ma(du_lieu_hop_le.get('manv'))
            if manv_moi and not Nhanvien.co_ton_tai(manv_moi):
                raise LoiDuLieuKhongHopLe(f'Mã nhân viên {manv_moi} không tồn tại')

        if 'nghd' in du_lieu_hop_le:
            nghd_moi = du_lieu_hop_le['nghd']

        tri_gia_moi: int | None = None
        ds_cthd_moi: list[Cthd] | None = None
        if 'cthd' in du_lieu_hop_le:
            gop_so_luong, bang_san_pham = self.gop_va_kiem_tra_san_pham(du_lieu_hop_le['cthd'])
            tri_gia_moi = sum(
                bang_san_pham[masp].tinh_thanh_tien(sl)
                for masp, sl in gop_so_luong.items()
            )
            ds_cthd_moi = [
                Cthd(sohd=hoa_don.sohd, masp=masp, sl=sl)
                for masp, sl in gop_so_luong.items()
            ]

        with transaction.atomic():
            hoa_don.makh = makh_moi
            hoa_don.manv = manv_moi
            hoa_don.nghd = nghd_moi
            if ds_cthd_moi is not None:
                hoa_don.trigia = tri_gia_moi
                Cthd.objects.filter(sohd=hoa_don.sohd).delete()
                Cthd.objects.bulk_create(ds_cthd_moi)
            hoa_don.save()

        return self.tao_du_lieu_hoa_don(hoa_don)

    def xoa_hoa_don(self, hoa_don: Hoadon, nguoi_dung: NguoiDungCoSo) -> None:
        if not nguoi_dung.co_quyen_sua_xoa_hoa_don():
            raise LoiKhongCoQuyen('Chỉ ADMIN mới có quyền sửa hoặc xóa hóa đơn')
        with transaction.atomic():
            Cthd.objects.filter(sohd=hoa_don.sohd).delete()
            hoa_don.delete()

    # ----- Nghiệp vụ CTHD đồng bộ TRIGIA -----
    def them_cthd(self, serializer) -> dict:
        sohd = serializer.validated_data['sohd']
        masp = serializer.validated_data['masp']

        if not Hoadon.co_ton_tai(sohd):
            raise LoiDuLieuKhongHopLe(f'Hóa đơn {sohd} không tồn tại')
        if not Sanpham.co_ton_tai(masp):
            raise LoiDuLieuKhongHopLe(f'Sản phẩm {masp} không tồn tại')
        if Cthd.ton_tai_khoa_kep(sohd, masp):
            raise LoiDuLieuKhongHopLe('Chi tiết hóa đơn này đã tồn tại')

        with transaction.atomic():
            serializer.save()
            tri_gia_moi = self.tinh_lai_tri_gia_hoa_don(sohd)

        ket_qua = dict(serializer.data)
        ket_qua['trigia_hoadon'] = tri_gia_moi
        return ket_qua

    def cap_nhat_cthd(self, cthd: Cthd, so_luong_moi: int) -> dict:
        with transaction.atomic():
            cthd.cap_nhat_so_luong(so_luong_moi)
            tri_gia_moi = self.tinh_lai_tri_gia_hoa_don(cthd.sohd)
        return {
            'sohd': cthd.sohd,
            'masp': cthd.masp,
            'sl': so_luong_moi,
            'trigia_hoadon': tri_gia_moi,
        }

    def xoa_cthd(self, cthd: Cthd) -> int:
        sohd = cthd.sohd
        with transaction.atomic():
            cthd.xoa_dong()
            return self.tinh_lai_tri_gia_hoa_don(sohd)


# ==================== SERVICE XÁC THỰC (AUTH) ====================
class XacThucService(BaseService):
    """Đóng gói nghiệp vụ đăng ký, đăng nhập, cấp Bearer Token và đọc thông tin phiên."""

    def __init__(
        self,
        token_salt: str = TaikhoanAuthentication.TOKEN_SALT,
        token_max_age: int = TaikhoanAuthentication.TOKEN_MAX_AGE,
    ):
        self._token_salt = token_salt
        self._token_max_age = token_max_age

    @property
    def token_salt(self) -> str:
        return self._token_salt

    @property
    def token_max_age(self) -> int:
        return self._token_max_age

    def tao_token(self, tai_khoan: Taikhoan) -> str:
        return signing.dumps({'matk': tai_khoan.matk}, salt=self._token_salt)

    def dang_ky(self, tendn, matkhau) -> dict:
        if not isinstance(tendn, str) or not isinstance(matkhau, str):
            raise LoiDuLieuKhongHopLe('Dữ liệu không hợp lệ')

        tendn_sach = tendn.strip()
        if not tendn_sach or len(tendn_sach) > 50 or len(matkhau) < 8:
            raise LoiDuLieuKhongHopLe('Tên đăng nhập không hợp lệ hoặc mật khẩu quá ngắn')

        if Taikhoan.objects.filter(tendn=tendn_sach).exists():
            raise LoiDuLieuKhongHopLe('Tên đăng nhập đã tồn tại')

        try:
            tai_khoan = Taikhoan(
                tendn=tendn_sach,
                vaitro=Taikhoan.VAI_TRO_USER,
                trangthai=True,
            )
            tai_khoan.dat_mat_khau(matkhau)
            tai_khoan.save()
        except IntegrityError:
            raise LoiDuLieuKhongHopLe('Không thể tạo tài khoản')

        return {
            'message': 'Đăng ký thành công',
            'matk': tai_khoan.matk,
            'tendn': tai_khoan.tendn,
            'vaitro': tai_khoan.vaitro,
        }

    def dang_nhap(self, tendn, matkhau) -> dict:
        if not isinstance(tendn, str) or not isinstance(matkhau, str):
            raise LoiDuLieuKhongHopLe('Dữ liệu không hợp lệ')

        try:
            tai_khoan = Taikhoan.objects.get(tendn=tendn)
        except Taikhoan.DoesNotExist:
            raise LoiXacThuc('Sai tên đăng nhập hoặc mật khẩu')

        if not tai_khoan.kiem_tra_mat_khau(matkhau):
            raise LoiXacThuc('Sai tên đăng nhập hoặc mật khẩu')

        if not tai_khoan.dang_hoat_dong():
            raise LoiKhongCoQuyen('Tài khoản đã bị khóa')

        token = self.tao_token(tai_khoan)
        return {
            'message': 'Đăng nhập thành công',
            'token': token,
            'expires_in': self._token_max_age,
            'matk': tai_khoan.matk,
            'tendn': tai_khoan.tendn,
            'vaitro': tai_khoan.vaitro,
        }

    def lay_thong_tin_tai_khoan(self, nguoi_dung) -> dict:
        if isinstance(nguoi_dung, NguoiDungCoSo):
            return nguoi_dung.to_dict()
        return {
            'matk': getattr(nguoi_dung, 'matk', None),
            'makh': getattr(nguoi_dung, 'makh', None),
            'tendn': getattr(nguoi_dung, 'tendn', None),
            'vaitro': getattr(nguoi_dung, 'vaitro', None),
            'is_authenticated': bool(getattr(nguoi_dung, 'is_authenticated', False)),
        }
