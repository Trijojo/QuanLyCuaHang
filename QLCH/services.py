"""
Tầng 4 (Service Layer - Service Pattern) - Đóng gói toàn bộ quy tắc nghiệp vụ và giao dịch CSDL:
- Hệ ngoại lệ nghiệp vụ: LoiNghiepVu -> LoiDuLieuKhongHopLe (400), LoiXacThuc (401),
  LoiKhongCoQuyen (403), LoiKhongTimThay (404), LoiXungDot (409).
- KhachHangService: tự sinh MAKH (KHxx), tạo hồ sơ khách hàng 1 lần duy nhất cho tài khoản mới
  (chặn tạo mã KH thứ 2 bằng 409 Conflict), xem & cập nhật thông tin cá nhân của USER.
- HoaDonService: lập hóa đơn 1 request (tự đếm SOHD, gộp trùng MASP, tự tính TRIGIA, bulk_create CTHD
  trong transaction.atomic()), cập nhật/xóa hóa đơn, và đồng bộ TRIGIA khi thao tác bảng CTHD.
- XacThucService: đăng ký, đăng nhập, ký Bearer Token (salt='qlbh-auth', 3600s), xem phiên và tự đổi mật khẩu.
"""

from datetime import date
from django.core import signing
from django.db import IntegrityError, transaction
from rest_framework import status

from .authentication import NguoiDungCoSo, TaikhoanAuthentication
from .models import Cthd, Hoadon, Khachhang, Nhanvien, Sanpham, Taikhoan
from .serializers import HoadonSerializer


# ==================== NGOẠI LỆ NGHIỆP VỤ (DOMAIN EXCEPTIONS) ====================
class LoiNghiepVu(Exception):
    """Ngoại lệ cơ sở mang thông điệp lỗi, mã HTTP status và dữ liệu chi tiết để tầng View chuyển thành Response."""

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
        """Đóng gói nội dung JSON trả về cho client khi phát sinh lỗi nghiệp vụ."""
        ket_qua = {'error': self._thong_bao}
        ket_qua.update(self._du_lieu_bo_sung)
        return ket_qua


class LoiDuLieuKhongHopLe(LoiNghiepVu):
    """Lỗi dữ liệu đầu vào hoặc vi phạm quy tắc nghiệp vụ (HTTP 400 Bad Request)."""

    ma_trang_thai_mac_dinh = status.HTTP_400_BAD_REQUEST


class LoiXacThuc(LoiNghiepVu):
    """Lỗi sai thông tin đăng nhập hoặc token không hợp lệ (HTTP 401 Unauthorized)."""

    ma_trang_thai_mac_dinh = status.HTTP_401_UNAUTHORIZED


class LoiKhongCoQuyen(LoiNghiepVu):
    """Lỗi không đủ vai trò/quyền sở hữu hoặc tài khoản bị khóa khi đăng nhập (HTTP 403 Forbidden)."""

    ma_trang_thai_mac_dinh = status.HTTP_403_FORBIDDEN


class LoiKhongTimThay(LoiNghiepVu):
    """Lỗi không tìm thấy bản ghi theo mã định danh (HTTP 404 Not Found)."""

    ma_trang_thai_mac_dinh = status.HTTP_404_NOT_FOUND


class LoiXungDot(LoiNghiepVu):
    """Lỗi xung đột trạng thái tài nguyên, vd: tài khoản đã gắn MAKH nhưng cố tạo thêm (HTTP 409 Conflict)."""

    ma_trang_thai_mac_dinh = status.HTTP_409_CONFLICT


# ==================== LỚP CHA SERVICE ====================
class BaseService:
    """Lớp cơ sở cho các Service nghiệp vụ, cung cấp tiện ích chuẩn hóa dữ liệu dùng chung."""

    @staticmethod
    def _chuan_hoa_ma(gia_tri: str | None) -> str | None:
        """Cắt khoảng trắng thừa của mã định danh; trả None nếu chuỗi rỗng."""
        return (gia_tri or '').strip() or None


# ==================== SERVICE HỒ SƠ KHÁCH HÀNG CÁ NHÂN ====================
class KhachHangService(BaseService):
    """
    Đóng gói nghiệp vụ tự phục vụ hồ sơ khách hàng cho tài khoản đang đăng nhập:
    - Tự sinh mã KH mới (KH01..KH99) và gắn vào TAIKHOAN.MAKH trong transaction.atomic().
    - Chặn tạo thêm mã KH thứ 2 (409 Conflict) nếu tài khoản đã gắn MAKH.
    - Cho phép USER xem & cập nhật thông tin cá nhân (hoten, dchi, sodt, ngsinh).
    """

    TIEN_TO_MAKH = 'KH'
    DO_DAI_MAKH_TOI_DA = 4
    CAC_TRUONG_TU_SUA = ('hoten', 'dchi', 'sodt', 'ngsinh')

    def tao_ma_khach_hang_moi(self) -> str:
        """Tự động sinh MAKH tăng dần theo định dạng KHxx (vd: KH10 -> KH11), tối đa KH99."""
        so_hien_tai = []
        for ma in Khachhang.objects.values_list('makh', flat=True):
            ma_sach = (ma or '').strip().upper()
            if ma_sach.startswith(self.TIEN_TO_MAKH):
                phan_so = ma_sach[len(self.TIEN_TO_MAKH):]
                if phan_so.isdigit():
                    so_hien_tai.append(int(phan_so))

        so_tiep_theo = (max(so_hien_tai) + 1) if so_hien_tai else 1
        makh_moi = f'{self.TIEN_TO_MAKH}{so_tiep_theo:02d}'
        if len(makh_moi) > self.DO_DAI_MAKH_TOI_DA:
            raise LoiDuLieuKhongHopLe('Mã khách hàng đã vượt quá giới hạn 4 ký tự (KH99)')
        return makh_moi

    def lay_ho_so_cua_toi(self, nguoi_dung: NguoiDungCoSo) -> Khachhang:
        """Lấy bản ghi Khachhang đang gắn với tài khoản hiện tại; báo 404 nếu chưa khởi tạo."""
        try:
            tai_khoan = Taikhoan.objects.select_related('makh').get(pk=nguoi_dung.matk)
        except Taikhoan.DoesNotExist:
            raise LoiKhongTimThay('Tài khoản không tồn tại')

        if not tai_khoan.da_co_khach_hang() or tai_khoan.makh is None:
            raise LoiKhongTimThay('Tài khoản chưa có thông tin khách hàng')
        return tai_khoan.makh

    def tao_ho_so_cua_toi(self, du_lieu_hop_le: dict, nguoi_dung: NguoiDungCoSo) -> Khachhang:
        """
        Tạo hồ sơ Khachhang mới (tự sinh MAKH) và gắn vào TAIKHOAN hiện tại trong transaction.atomic().
        Nếu tài khoản đã có MAKH -> chặn ngay bằng LoiXungDot (409 Conflict).
        """
        with transaction.atomic():
            try:
                tai_khoan = Taikhoan.objects.get(pk=nguoi_dung.matk)
            except Taikhoan.DoesNotExist:
                raise LoiKhongTimThay('Tài khoản không tồn tại')

            if tai_khoan.da_co_khach_hang():
                raise LoiXungDot(
                    f'Tài khoản đã có mã khách hàng ({tai_khoan.makh_id}), không được tạo thêm mã khách hàng mới'
                )

            makh_moi = self.tao_ma_khach_hang_moi()
            khach_hang = Khachhang.objects.create(
                makh=makh_moi,
                hoten=du_lieu_hop_le.get('hoten'),
                dchi=du_lieu_hop_le.get('dchi'),
                sodt=du_lieu_hop_le.get('sodt'),
                ngsinh=du_lieu_hop_le.get('ngsinh'),
                doanhso=0,
                ngdk=date.today(),
            )
            tai_khoan.makh = khach_hang
            tai_khoan.save(update_fields=['makh'])

        return khach_hang

    def cap_nhat_ho_so_cua_toi(self, khach_hang: Khachhang, du_lieu_hop_le: dict) -> Khachhang:
        """Chỉ cập nhật các trường thông tin cá nhân được phép sửa (khóa makh, ngdk, doanhso)."""
        for ten_truong in self.CAC_TRUONG_TU_SUA:
            if ten_truong in du_lieu_hop_le:
                setattr(khach_hang, ten_truong, du_lieu_hop_le[ten_truong])
        khach_hang.save()
        return khach_hang


# ==================== SERVICE HÓA ĐƠN & CTHD ====================
class HoaDonService(BaseService):
    """Đóng gói toàn bộ nghiệp vụ lập/cập nhật/xóa hóa đơn và tự động đồng bộ CTHD <-> HOADON.TRIGIA."""

    SO_HOA_DON_MAC_DINH = 1001
    DO_DAI_SOHD_TOI_DA = 4

    def tao_so_hoa_don_moi(self) -> str:
        """Tự động sinh SOHD tăng dần (max + 1, mặc định '1001'), giới hạn tối đa 4 ký tự (9999)."""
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
        """Ủy quyền cho Hoadon.tinh_lai_trigia() để đồng bộ lại cột TRIGIA sau khi thay đổi CTHD."""
        hoa_don = Hoadon.tim_theo_ma(sohd)
        if not hoa_don:
            return 0
        return hoa_don.tinh_lai_trigia(luu=True)

    def gop_va_kiem_tra_san_pham(
        self, danh_sach_nhap: list[dict]
    ) -> tuple[dict[str, int], dict[str, Sanpham]]:
        """
        Gộp cộng dồn số lượng các mã sản phẩm bị trùng trong cùng 1 request,
        đồng thời xác minh toàn bộ mã sản phẩm đều tồn tại trong bảng SANPHAM.
        """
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
        """Xây dựng JSON chi tiết hóa đơn kèm danh sách dòng cthd (tensp, gia, sl, thanh_tien)."""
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
        """Lọc danh sách hóa đơn đa hình theo vai trò (ADMIN thấy hết; USER chỉ thấy hóa đơn của MAKH mình)."""
        queryset = Hoadon.objects.all()
        if isinstance(nguoi_dung, NguoiDungCoSo):
            return nguoi_dung.loc_danh_sach_hoa_don(queryset)
        return queryset.none()

    def lap_hoa_don(self, du_lieu_hop_le: dict, nguoi_dung: NguoiDungCoSo) -> dict:
        """
        Nghiệp vụ lập hóa đơn trong 1 request:
        1. Kiểm tra quyền lập hóa đơn cho MAKH mục tiêu (đa hình trên NguoiDungCoSo).
        2. Kiểm tra tồn tại MAKH, MANV và gộp/xác minh danh sách MASP.
        3. Tự tính TRIGIA, tự sinh SOHD, tạo HOADON và bulk_create CTHD trong transaction.atomic().
        """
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

        # Đảm bảo tạo HOADON và toàn bộ CTHD thành công cùng lúc hoặc rollback sạch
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
        """
        Cập nhật hóa đơn (chỉ ADMIN): cho phép đổi makh/manv/nghd và tùy chọn thay toàn bộ danh sách cthd
        kèm tính lại TRIGIA trong transaction.atomic().
        """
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
        """Xóa hóa đơn kèm toàn bộ dòng CTHD liên quan trong transaction.atomic() (chỉ ADMIN)."""
        if not nguoi_dung.co_quyen_sua_xoa_hoa_don():
            raise LoiKhongCoQuyen('Chỉ ADMIN mới có quyền sửa hoặc xóa hóa đơn')
        with transaction.atomic():
            Cthd.objects.filter(sohd=hoa_don.sohd).delete()
            hoa_don.delete()

    # ----- Nghiệp vụ CTHD tự động đồng bộ HOADON.TRIGIA -----
    def them_cthd(self, serializer) -> dict:
        """Thêm 1 dòng CTHD mới sau khi kiểm tra tồn tại HOADON/SANPHAM và chặn trùng khóa kép (SOHD, MASP)."""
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
        """Cập nhật số lượng 1 dòng CTHD theo khóa kép và tự tính lại TRIGIA hóa đơn."""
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
        """Xóa 1 dòng CTHD theo khóa kép và đồng bộ lại TRIGIA hóa đơn."""
        sohd = cthd.sohd
        with transaction.atomic():
            cthd.xoa_dong()
            return self.tinh_lai_tri_gia_hoa_don(sohd)


# ==================== SERVICE XÁC THỰC (AUTH) ====================
class XacThucService(BaseService):
    """Đóng gói nghiệp vụ đăng ký, đăng nhập, ký Bearer Token (qlbh-auth, 3600s) và đọc thông tin phiên."""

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
        """Ký Bearer Token chứa matk bằng django.core.signing với salt='qlbh-auth'."""
        return signing.dumps({'matk': tai_khoan.matk}, salt=self._token_salt)

    def dang_ky(self, tendn, matkhau) -> dict:
        """Đăng ký tài khoản USER mới: kiểm tra định dạng, độ dài mật khẩu >= 8, chặn trùng tendn và băm PBKDF2."""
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
        """Xác thực tài khoản & mật khẩu băm, chặn tài khoản bị khóa (403) và cấp Bearer Token (3600s)."""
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
        """Trả thông tin người dùng đang đăng nhập (phục vụ GET /api/auth/me/)."""
        if isinstance(nguoi_dung, NguoiDungCoSo):
            return nguoi_dung.to_dict()
        return {
            'matk': getattr(nguoi_dung, 'matk', None),
            'makh': getattr(nguoi_dung, 'makh', None),
            'tendn': getattr(nguoi_dung, 'tendn', None),
            'vaitro': getattr(nguoi_dung, 'vaitro', None),
            'is_authenticated': bool(getattr(nguoi_dung, 'is_authenticated', False)),
        }

    def doi_mat_khau(self, nguoi_dung: NguoiDungCoSo, matkhau_cu: str, matkhau_moi: str) -> dict:
        """Cho phép tài khoản đang đăng nhập tự đổi mật khẩu sau khi xác minh đúng mật khẩu cũ."""
        try:
            tai_khoan = Taikhoan.objects.get(pk=nguoi_dung.matk)
        except Taikhoan.DoesNotExist:
            raise LoiKhongTimThay('Tài khoản không tồn tại')

        if not tai_khoan.kiem_tra_mat_khau(matkhau_cu):
            raise LoiDuLieuKhongHopLe('Mật khẩu cũ không chính xác')

        try:
            tai_khoan.dat_mat_khau(matkhau_moi)
        except ValueError as loi:
            raise LoiDuLieuKhongHopLe(str(loi))

        tai_khoan.save(update_fields=['matkhau'])
        return {'message': 'Đổi mật khẩu thành công'}
