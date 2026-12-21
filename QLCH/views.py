"""
Tầng 5 (Presentation / View Layer) - 100% Class-Based Views áp dụng Template Method Pattern:
- BaseQLCHAPIView: lớp gốc cung cấp guard model/serializer và chuyển LoiNghiepVu -> Response.
- BaseDanhSachAPIView: khung chuẩn GET (danh sách) & POST (tạo mới) cùng các hook cho view con ghi đè.
- BaseChiTietAPIView: khung chuẩn GET / PUT / PATCH / DELETE cùng kiểm tra quyền mức đối tượng.
- 15 View con tương ứng đủ 15 tuyến API, phân quyền qua permission_classes trước khi vào hàm CRUD.
"""

from django.core.exceptions import ObjectDoesNotExist
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.views import APIView

from .authentication import NguoiDungCoSo
from .models import BaseQLCHModel, Cthd, Hoadon, Khachhang, Nhanvien, Sanpham, Taikhoan
from .permission import IsAdmin, IsAdminOrOwnerHoaDon, IsAdminOrOwnerKhachHang, IsAdminOrReadOnly
from .serializers import (
    CapNhatHoaDonSerializer,
    CthdSerializer,
    DoiMatKhauSerializer,
    HoadonSerializer,
    HoSoKhachHangSerializer,
    KhachHangSerializer,
    LapHoaDonSerializer,
    NhanvienSerializer,
    SanPhamSerializer,
    TaikhoanSerializer,
)
from .services import (
    HoaDonService,
    KhachHangService,
    LoiKhongCoQuyen,
    LoiKhongTimThay,
    LoiNghiepVu,
    XacThucService,
)


# ==================== LỚP CHA VIEW (TEMPLATE METHOD PATTERN) ====================
class BaseQLCHAPIView(APIView):
    """Lớp cơ sở cho toàn bộ APIView của QLCH, cung cấp các hook chung và bộ chuyển đổi ngoại lệ nghiệp vụ."""

    model: type[BaseQLCHModel] | None = None
    serializer_class: type[BaseSerializer] | None = None
    ten_doi_tuong: str = 'Đối tượng'

    def lay_model(self) -> type[BaseQLCHModel]:
        """Trả lớp Model của view; báo lỗi sớm nếu view con quên khai báo thuộc tính model."""
        if self.model is None:
            raise NotImplementedError(f'{self.__class__.__name__} phải khai báo thuộc tính model')
        return self.model

    def lay_serializer_class(self) -> type[BaseSerializer]:
        """Trả lớp Serializer của view; báo lỗi sớm nếu view con quên khai báo serializer_class."""
        if self.serializer_class is None:
            raise NotImplementedError(f'{self.__class__.__name__} phải khai báo thuộc tính serializer_class')
        return self.serializer_class

    def lay_queryset(self):
        """Trả QuerySet mặc định lấy toàn bộ bản ghi của model."""
        return self.lay_model().objects.all()

    def lay_serializer(self, *args, **kwargs) -> BaseSerializer:
        """Khởi tạo đối tượng serializer từ serializer_class đã khai báo."""
        lop_serializer = self.lay_serializer_class()
        return lop_serializer(*args, **kwargs)

    @staticmethod
    def xu_ly_loi_nghiep_vu(loi: LoiNghiepVu) -> Response:
        """Chuyển đổi ngoại lệ LoiNghiepVu ở tầng Service thành HTTP JSON Response đúng mã trạng thái."""
        return Response(loi.to_dict(), status=loi.ma_trang_thai)


class BaseDanhSachAPIView(BaseQLCHAPIView):
    """
    Template Method cho nhóm endpoint danh sách (GET lấy danh sách, POST tạo mới).
    Các view con chỉ cần khai báo model/serializer_class/permission_classes hoặc ghi đè đúng hook cần tùy biến.
    """

    # ----- Các hook mở rộng cho lớp con -----
    def lay_danh_sach(self, request):
        """Hook lấy tập dữ liệu cho GET (mặc định trả toàn bộ bảng)."""
        return self.lay_queryset()

    def du_lieu_danh_sach(self, queryset, request):
        """Hook serialize danh sách bản ghi sang JSON."""
        return self.lay_serializer(queryset, many=True).data

    def chuan_bi_du_lieu_tao(self, request):
        """Hook tiền xử lý dữ liệu đầu vào trước khi đưa vào serializer tạo mới."""
        return request.data

    def lay_serializer_tao(self, data):
        """Hook chọn serializer validate cho POST (Hóa đơn ghi đè bằng LapHoaDonSerializer)."""
        return self.lay_serializer(data=data)

    def thuc_hien_tao(self, serializer, request):
        """Hook thực thi lưu bản ghi mới (mặc định serializer.save(); view phức tạp gọi Service)."""
        serializer.save()
        return serializer.data

    # ----- Template Method xử lý HTTP GET / POST -----
    def get(self, request, *args, **kwargs):
        """Luồng chuẩn READ danh sách -> trả 200 OK."""
        try:
            queryset = self.lay_danh_sach(request)
            return Response(self.du_lieu_danh_sach(queryset, request))
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)

    def post(self, request, *args, **kwargs):
        """Luồng chuẩn CREATE bản ghi: chuẩn bị -> validate (400) -> thực hiện tạo -> trả 201 Created."""
        try:
            du_lieu = self.chuan_bi_du_lieu_tao(request)
            serializer = self.lay_serializer_tao(data=du_lieu)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            ket_qua = self.thuc_hien_tao(serializer, request)
            return Response(ket_qua, status=status.HTTP_201_CREATED)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)


class BaseChiTietAPIView(BaseQLCHAPIView):
    """
    Template Method cho nhóm endpoint chi tiết 1 bản ghi (GET, PUT, PATCH, DELETE).
    """

    lookup_url_kwarg: str = 'pk'

    # ----- Các hook mở rộng cho lớp con -----
    def lay_doi_tuong(self, request, **kwargs):
        """Hook tìm bản ghi theo tham số khóa chính trên URL; ném 404 nếu không tồn tại."""
        ma = kwargs[self.lookup_url_kwarg]
        try:
            return self.lay_queryset().get(pk=ma)
        except ObjectDoesNotExist:
            raise LoiKhongTimThay(f'{self.ten_doi_tuong} không tồn tại')

    def kiem_tra_quyen_doi_tuong(self, request, doi_tuong) -> None:
        """Hook kiểm tra phân quyền mức bản ghi (object-level permission) trước khi đọc/sửa/xóa."""
        self.check_object_permissions(request, doi_tuong)

    def du_lieu_chi_tiet(self, doi_tuong, request):
        """Hook serialize chi tiết 1 bản ghi cho GET."""
        return self.lay_serializer(doi_tuong).data

    def chuan_bi_du_lieu_cap_nhat(self, request, doi_tuong, partial: bool):
        """Hook tiền xử lý dữ liệu đầu vào trước khi cập nhật PUT/PATCH."""
        return request.data

    def lay_serializer_cap_nhat(self, doi_tuong, data, partial: bool):
        """Hook chọn serializer cập nhật (partial=False cho PUT, partial=True cho PATCH)."""
        return self.lay_serializer(doi_tuong, data=data, partial=partial)

    def thuc_hien_cap_nhat(self, doi_tuong, serializer, request, partial: bool):
        """Hook lưu cập nhật và trả dữ liệu JSON sau khi cập nhật."""
        serializer.save()
        return serializer.data

    def thuc_hien_xoa(self, doi_tuong, request) -> None:
        """Hook xóa bản ghi (view phức tạp ghi đè để xóa kèm dữ liệu liên quan trong transaction)."""
        doi_tuong.delete()

    # ----- Luồng nội bộ & Template Method xử lý HTTP GET / PUT / PATCH / DELETE -----
    def _xu_ly_cap_nhat(self, request, partial: bool, **kwargs):
        """Luồng dùng chung cho PUT & PATCH: tìm bản ghi -> kiểm tra quyền -> validate -> lưu -> 200 OK."""
        try:
            doi_tuong = self.lay_doi_tuong(request, **kwargs)
            self.kiem_tra_quyen_doi_tuong(request, doi_tuong)
            du_lieu = self.chuan_bi_du_lieu_cap_nhat(request, doi_tuong, partial)
            serializer = self.lay_serializer_cap_nhat(doi_tuong, data=du_lieu, partial=partial)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            ket_qua = self.thuc_hien_cap_nhat(doi_tuong, serializer, request, partial)
            return Response(ket_qua)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)

    def get(self, request, *args, **kwargs):
        """Luồng chuẩn READ chi tiết 1 bản ghi -> trả 200 OK."""
        try:
            doi_tuong = self.lay_doi_tuong(request, **kwargs)
            self.kiem_tra_quyen_doi_tuong(request, doi_tuong)
            return Response(self.du_lieu_chi_tiet(doi_tuong, request))
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)

    def put(self, request, *args, **kwargs):
        """Luồng chuẩn UPDATE toàn phần (partial=False)."""
        return self._xu_ly_cap_nhat(request, partial=False, **kwargs)

    def patch(self, request, *args, **kwargs):
        """Luồng chuẩn UPDATE một phần (partial=True)."""
        return self._xu_ly_cap_nhat(request, partial=True, **kwargs)

    def delete(self, request, *args, **kwargs):
        """Luồng chuẩn DELETE bản ghi -> trả 204 No Content."""
        try:
            doi_tuong = self.lay_doi_tuong(request, **kwargs)
            self.kiem_tra_quyen_doi_tuong(request, doi_tuong)
            self.thuc_hien_xoa(doi_tuong, request)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)


# ==================== 1. SẢN PHẨM (GET công khai; C/U/D chỉ ADMIN) ====================
class DanhSachSanPhamAPIView(BaseDanhSachAPIView):
    """GET/POST /api/sanpham/ - Xem danh sách sản phẩm công khai; thêm mới chỉ ADMIN."""

    permission_classes = [IsAdminOrReadOnly]
    model = Sanpham
    serializer_class = SanPhamSerializer
    ten_doi_tuong = 'Sản phẩm'


class ChiTietSanPhamAPIView(BaseChiTietAPIView):
    """GET/PUT/PATCH/DELETE /api/sanpham/<MASP>/ - Xem công khai; sửa/xóa chỉ ADMIN."""

    permission_classes = [IsAdminOrReadOnly]
    model = Sanpham
    serializer_class = SanPhamSerializer
    ten_doi_tuong = 'Sản phẩm'
    lookup_url_kwarg = 'MASP'


# ==================== 2. KHÁCH HÀNG (Danh sách chỉ ADMIN; Hồ sơ cá nhân & Chi tiết đa hình) ====================
class DanhSachKhachHangAPIView(BaseDanhSachAPIView):
    """GET/POST /api/khachhang/ - Quản lý toàn bộ danh sách khách hàng (chỉ ADMIN)."""

    permission_classes = [IsAdmin]
    model = Khachhang
    serializer_class = KhachHangSerializer
    ten_doi_tuong = 'Khách hàng'


class HoSoKhachHangAPIView(BaseChiTietAPIView):
    """
    GET/POST/PUT/PATCH /api/khachhang/me/ - Hồ sơ khách hàng của tài khoản đang đăng nhập:
    - POST: điền thông tin khách hàng lần đầu (tự sinh MAKH, gắn TAIKHOAN.MAKH; chặn tạo mã thứ 2 bằng 409).
    - GET: xem thông tin khách hàng của bản thân (404 nếu chưa điền).
    - PUT/PATCH: tự chỉnh sửa thông tin cá nhân (hoten, dchi, sodt, ngsinh; khóa makh, ngdk, doanhso).
    - DELETE: không cho phép tự xóa (403).
    """

    permission_classes = [IsAuthenticated]
    model = Khachhang
    serializer_class = HoSoKhachHangSerializer
    ten_doi_tuong = 'Hồ sơ khách hàng'
    service_class = KhachHangService

    def tao_service(self) -> KhachHangService:
        return self.service_class()

    def lay_doi_tuong(self, request, **kwargs):
        return self.tao_service().lay_ho_so_cua_toi(request.user)

    def post(self, request, *args, **kwargs):
        """Tạo hồ sơ khách hàng 1 lần duy nhất cho tài khoản hiện tại (tự sinh MAKH)."""
        try:
            serializer = self.lay_serializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            khach_hang = self.tao_service().tao_ho_so_cua_toi(serializer.validated_data, request.user)
            return Response(self.lay_serializer(khach_hang).data, status=status.HTTP_201_CREATED)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)

    def thuc_hien_cap_nhat(self, doi_tuong, serializer, request, partial: bool):
        khach_hang = self.tao_service().cap_nhat_ho_so_cua_toi(doi_tuong, serializer.validated_data)
        return self.lay_serializer(khach_hang).data

    def thuc_hien_xoa(self, doi_tuong, request) -> None:
        raise LoiKhongCoQuyen('Không được phép tự xóa hồ sơ khách hàng')


class ChiTietKhachHangAPIView(BaseChiTietAPIView):
    """
    GET/PUT/PATCH/DELETE /api/khachhang/<MAKH>/:
    - ADMIN: toàn quyền xem, sửa (KhachHangSerializer), xóa mọi khách hàng.
    - USER: chỉ xem & chỉnh sửa thông tin cá nhân của đúng MAKH gắn với mình (HoSoKhachHangSerializer);
      bị chặn 403 khi truy cập khách hàng khác hoặc khi DELETE.
    """

    permission_classes = [IsAuthenticated]
    object_permission_class = IsAdminOrOwnerKhachHang
    model = Khachhang
    serializer_class = KhachHangSerializer
    ten_doi_tuong = 'Khách hàng'
    lookup_url_kwarg = 'MAKH'

    def kiem_tra_quyen_doi_tuong(self, request, doi_tuong) -> None:
        quyen = self.object_permission_class()
        if not quyen.has_object_permission(request, self, doi_tuong):
            raise LoiKhongCoQuyen(quyen.message)

    def lay_serializer_cap_nhat(self, doi_tuong, data, partial: bool):
        nguoi_dung = getattr(self.request, 'user', None)
        if isinstance(nguoi_dung, NguoiDungCoSo) and not nguoi_dung.la_admin():
            return HoSoKhachHangSerializer(doi_tuong, data=data, partial=partial)
        return super().lay_serializer_cap_nhat(doi_tuong, data=data, partial=partial)


# ==================== 3. NHÂN VIÊN (Toàn bộ CRUD chỉ ADMIN) ====================
class DanhSachNhanVienAPIView(BaseDanhSachAPIView):
    """GET/POST /api/nhanvien/ - Quản lý danh sách nhân viên (chỉ ADMIN)."""

    permission_classes = [IsAdmin]
    model = Nhanvien
    serializer_class = NhanvienSerializer
    ten_doi_tuong = 'Nhân viên'


class ChiTietNhanVienAPIView(BaseChiTietAPIView):
    """GET/PUT/PATCH/DELETE /api/nhanvien/<MANV>/ - Chi tiết, sửa, xóa nhân viên (chỉ ADMIN)."""

    permission_classes = [IsAdmin]
    model = Nhanvien
    serializer_class = NhanvienSerializer
    ten_doi_tuong = 'Nhân viên'
    lookup_url_kwarg = 'MANV'


# ==================== 4. HÓA ĐƠN (Lập HĐ 1 request & phân quyền đa hình) ====================
class DanhSachHoaDonAPIView(BaseDanhSachAPIView):
    """
    GET/POST /api/hoadon/:
    - GET: ADMIN xem toàn bộ hóa đơn; USER chỉ xem hóa đơn thuộc MAKH của mình.
    - POST: lập hóa đơn kèm danh sách CTHD trong 1 request qua HoaDonService.
    """

    permission_classes = [IsAuthenticated]
    model = Hoadon
    serializer_class = HoadonSerializer
    ten_doi_tuong = 'Hóa đơn'
    service_class = HoaDonService

    def tao_service(self) -> HoaDonService:
        return self.service_class()

    def lay_danh_sach(self, request):
        return self.tao_service().lay_danh_sach_hoa_don(request.user)

    def lay_serializer_tao(self, data):
        return LapHoaDonSerializer(data=data)

    def thuc_hien_tao(self, serializer, request):
        return self.tao_service().lap_hoa_don(serializer.validated_data, request.user)


class ChiTietHoaDonAPIView(BaseChiTietAPIView):
    """
    GET/PUT/PATCH/DELETE /api/hoadon/<SOHD>/:
    - GET: ADMIN xem mọi hóa đơn; USER chỉ xem hóa đơn thuộc MAKH của mình (kèm mảng cthd).
    - PUT/PATCH/DELETE: chỉ ADMIN; cập nhật/xóa đồng bộ bảng CTHD trong transaction.atomic().
    """

    permission_classes = [IsAuthenticated]
    object_permission_class = IsAdminOrOwnerHoaDon
    model = Hoadon
    serializer_class = HoadonSerializer
    ten_doi_tuong = 'Hóa đơn'
    lookup_url_kwarg = 'SOHD'
    service_class = HoaDonService

    def tao_service(self) -> HoaDonService:
        return self.service_class()

    def kiem_tra_quyen_doi_tuong(self, request, doi_tuong) -> None:
        """Gọi IsAdminOrOwnerHoaDon để kiểm tra quyền đa hình mức bản ghi và trả 403 đúng thông điệp."""
        quyen = self.object_permission_class()
        if not quyen.has_object_permission(request, self, doi_tuong):
            raise LoiKhongCoQuyen(quyen.message)

    def du_lieu_chi_tiet(self, doi_tuong, request):
        return self.tao_service().tao_du_lieu_hoa_don(doi_tuong)

    def lay_serializer_cap_nhat(self, doi_tuong, data, partial: bool):
        return CapNhatHoaDonSerializer(data=data)

    def thuc_hien_cap_nhat(self, doi_tuong, serializer, request, partial: bool):
        return self.tao_service().cap_nhat_hoa_don(doi_tuong, serializer.validated_data, request.user)

    def thuc_hien_xoa(self, doi_tuong, request) -> None:
        self.tao_service().xoa_hoa_don(doi_tuong, request.user)


# ==================== 5. CHI TIẾT HÓA ĐƠN - CTHD (Tự đồng bộ TRIGIA, chỉ ADMIN) ====================
class DanhSachCthdAPIView(BaseDanhSachAPIView):
    """GET/POST /api/cthd/ - Xem danh sách và thêm dòng CTHD mới kèm tự tính lại HOADON.TRIGIA."""

    permission_classes = [IsAdmin]
    model = Cthd
    serializer_class = CthdSerializer
    ten_doi_tuong = 'Chi tiết hóa đơn'
    service_class = HoaDonService

    def tao_service(self) -> HoaDonService:
        return self.service_class()

    def thuc_hien_tao(self, serializer, request):
        return self.tao_service().them_cthd(serializer)


class ChiTietCthdAPIView(BaseChiTietAPIView):
    """GET/PUT/PATCH/DELETE /api/cthd/<SOHD>/<MASP>/ - Thao tác theo khóa kép (SOHD, MASP) & đồng bộ TRIGIA."""

    permission_classes = [IsAdmin]
    model = Cthd
    serializer_class = CthdSerializer
    ten_doi_tuong = 'Chi tiết hóa đơn'
    service_class = HoaDonService

    def tao_service(self) -> HoaDonService:
        return self.service_class()

    def lay_doi_tuong(self, request, **kwargs):
        """Ghi đè tìm đối tượng bằng khóa kép (SOHD, MASP) thay vì khóa đơn."""
        cthd = Cthd.tim_theo_khoa_kep(kwargs['SOHD'], kwargs['MASP'])
        if not cthd:
            raise LoiKhongTimThay('Chi tiết hóa đơn không tồn tại')
        return cthd

    def thuc_hien_cap_nhat(self, doi_tuong, serializer, request, partial: bool):
        so_luong_moi = serializer.validated_data.get('sl', doi_tuong.sl)
        return self.tao_service().cap_nhat_cthd(doi_tuong, so_luong_moi)

    def thuc_hien_xoa(self, doi_tuong, request) -> None:
        self.tao_service().xoa_cthd(doi_tuong)


# ==================== 6. TÀI KHOẢN (Quản trị tài khoản, chỉ ADMIN) ====================
class DanhSachTaiKhoanAPIView(BaseDanhSachAPIView):
    """GET/POST /api/taikhoan/ - Danh sách & tạo mới tài khoản (chỉ ADMIN, ẩn matkhau)."""

    permission_classes = [IsAdmin]
    model = Taikhoan
    serializer_class = TaikhoanSerializer
    ten_doi_tuong = 'Tài khoản'


class ChiTietTaiKhoanAPIView(BaseChiTietAPIView):
    """GET/PUT/PATCH/DELETE /api/taikhoan/<MATK>/ - Xem, sửa, khóa/mở khóa, xóa tài khoản (chỉ ADMIN)."""

    permission_classes = [IsAdmin]
    model = Taikhoan
    serializer_class = TaikhoanSerializer
    ten_doi_tuong = 'Tài khoản'
    lookup_url_kwarg = 'MATK'


# ==================== 7. XÁC THỰC - AUTH (Đăng ký, Đăng nhập Bearer Token, Xem phiên) ====================
class BaseAuthAPIView(BaseQLCHAPIView):
    """Lớp cha chung cho nhóm endpoint xác thực, ủy quyền nghiệp vụ cho XacThucService."""

    service_class = XacThucService

    def tao_service(self) -> XacThucService:
        return self.service_class()


class DangKyAPIView(BaseAuthAPIView):
    """POST /api/auth/register/ - Đăng ký tài khoản USER công khai (AllowAny)."""

    permission_classes = [AllowAny]

    def post(self, request):
        try:
            ket_qua = self.tao_service().dang_ky(
                request.data.get('tendn', ''),
                request.data.get('matkhau', ''),
            )
            return Response(ket_qua, status=status.HTTP_201_CREATED)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)


class DangNhapAPIView(BaseAuthAPIView):
    """POST /api/auth/login/ - Đăng nhập công khai (AllowAny), cấp Bearer Token (qlbh-auth, 3600s)."""

    permission_classes = [AllowAny]

    def post(self, request):
        try:
            ket_qua = self.tao_service().dang_nhap(
                request.data.get('tendn', ''),
                request.data.get('matkhau', ''),
            )
            return Response(ket_qua, status=status.HTTP_200_OK)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)


class ThongTinTaiKhoanAPIView(BaseAuthAPIView):
    """
    GET/PATCH /api/auth/me/ (IsAuthenticated):
    - GET: đọc thông tin phiên hiện tại từ Bearer Token.
    - PATCH: cho phép người dùng tự đổi mật khẩu của chính mình (cần matkhau_cu và matkhau_moi >= 8 ký tự).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        ket_qua = self.tao_service().lay_thong_tin_tai_khoan(request.user)
        return Response(ket_qua, status=status.HTTP_200_OK)

    def patch(self, request):
        try:
            serializer = DoiMatKhauSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            ket_qua = self.tao_service().doi_mat_khau(
                request.user,
                serializer.validated_data['matkhau_cu'],
                serializer.validated_data['matkhau_moi'],
            )
            return Response(ket_qua, status=status.HTTP_200_OK)
        except LoiNghiepVu as loi:
            return self.xu_ly_loi_nghiep_vu(loi)
