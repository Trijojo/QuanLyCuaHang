"""
Tầng 3 (Serializer Layer) - Chuyển đổi dữ liệu giữa Model <-> JSON và kiểm tra hợp lệ đầu vào:
- Kế thừa & Đóng gói: KhoaChinhReadOnlySerializer bảo vệ khóa chính (đơn hoặc kép) ở chế độ read-only
  khi cập nhật (PUT/PATCH), tránh trùng lặp logic pop khóa chính ở 6 serializer con.
- Input Serializer: BaseHoaDonInputSerializer -> LapHoaDonSerializer & CapNhatHoaDonSerializer
  phục vụ nghiệp vụ lập/sửa hóa đơn 1 request (hỗ trợ cả khóa 'cthd' lẫn alias 'san_pham').
"""

from collections.abc import Mapping
from rest_framework import serializers

from .models import Cthd, Hoadon, Khachhang, Nhanvien, Sanpham, Taikhoan


# ==================== LỚP CHA SERIALIZER (INHERITANCE & ENCAPSULATION) ====================
class KhoaChinhReadOnlySerializer(serializers.ModelSerializer):
    """
    Lớp cha bảo vệ khóa chính (đơn hoặc kép) ở chế độ read-only khi cập nhật (self.instance != None),
    đồng thời vẫn cho phép truyền khóa chính khi tạo mới bản ghi (POST).
    """

    truong_khoa_chinh: tuple[str, ...] | str | None = None

    def _lay_danh_sach_khoa_chinh(self) -> tuple[str, ...]:
        """Xác định danh sách trường khóa chính cần khóa read-only (tự dò PK từ Meta.model nếu không khai báo)."""
        if isinstance(self.truong_khoa_chinh, str):
            return (self.truong_khoa_chinh,)
        if self.truong_khoa_chinh:
            return tuple(self.truong_khoa_chinh)
        meta = getattr(self, 'Meta', None)
        model = getattr(meta, 'model', None)
        pk_field = getattr(getattr(model, '_meta', None), 'pk', None)
        return (pk_field.name,) if pk_field else ()

    def get_fields(self):
        """Tự động chuyển các trường khóa chính sang read_only=True khi serializer chạy ở chế độ cập nhật."""
        fields = super().get_fields()
        if self.instance is not None:
            for ten_truong in self._lay_danh_sach_khoa_chinh():
                if ten_truong in fields:
                    fields[ten_truong].read_only = True
        return fields

    def update(self, instance, validated_data):
        """Loại bỏ trường khóa chính khỏi validated_data trước khi cập nhật để bảo vệ định danh bản ghi."""
        for ten_truong in self._lay_danh_sach_khoa_chinh():
            validated_data.pop(ten_truong, None)
        return super().update(instance, validated_data)


# ==================== CÁC MODEL SERIALIZER CON ====================
class SanPhamSerializer(KhoaChinhReadOnlySerializer):
    """Serializer cho bảng SANPHAM: khóa read-only MASP khi sửa và kiểm tra đơn giá > 0."""

    truong_khoa_chinh = ('masp',)

    class Meta:
        model = Sanpham
        fields = ['masp', 'tensp', 'dvt', 'nuocsx', 'gia']

    def validate_gia(self, value):
        """Đảm bảo đơn giá sản phẩm luôn dương (> 0 VNĐ)."""
        if value <= 0:
            raise serializers.ValidationError('Giá phải lớn hơn 0')
        return value


class KhachHangSerializer(KhoaChinhReadOnlySerializer):
    """Serializer cho bảng KHACHHANG (dành cho ADMIN): khóa read-only MAKH khi sửa và chặn doanh số âm."""

    truong_khoa_chinh = ('makh',)

    class Meta:
        model = Khachhang
        fields = ['makh', 'hoten', 'dchi', 'sodt', 'ngsinh', 'ngdk', 'doanhso']

    def validate_doanhso(self, value):
        """Đảm bảo doanh số tích lũy của khách hàng không âm."""
        if value is not None and value < 0:
            raise serializers.ValidationError('Doanh số không được âm')
        return value


class HoSoKhachHangSerializer(KhoaChinhReadOnlySerializer):
    """
    Serializer tự phục vụ dành cho USER khi tạo lần đầu hoặc chỉnh sửa thông tin cá nhân:
    - Chỉ cho phép nhập/sửa: hoten (bắt buộc), dchi, sodt, ngsinh.
    - Khóa cứng read_only: makh (tự sinh), ngdk (tự gán ngày tạo), doanhso (mặc định 0).
    """

    truong_khoa_chinh = ('makh',)
    hoten = serializers.CharField(max_length=40, required=True, allow_blank=False)

    class Meta:
        model = Khachhang
        fields = ['makh', 'hoten', 'dchi', 'sodt', 'ngsinh', 'ngdk', 'doanhso']
        read_only_fields = ['makh', 'ngdk', 'doanhso']

    def validate_hoten(self, value: str) -> str:
        ten = value.strip()
        if not ten:
            raise serializers.ValidationError('Họ tên không được để trống')
        return ten

    def update(self, instance, validated_data):
        """Đảm bảo USER không thể ghi đè các trường quản trị (makh, ngdk, doanhso) kể cả khi truyền trực tiếp."""
        for truong_khoa in ('makh', 'ngdk', 'doanhso'):
            validated_data.pop(truong_khoa, None)
        return super().update(instance, validated_data)


class NhanvienSerializer(KhoaChinhReadOnlySerializer):
    """Serializer cho bảng NHANVIEN: khóa read-only MANV khi cập nhật."""

    truong_khoa_chinh = ('manv',)

    class Meta:
        model = Nhanvien
        fields = ['manv', 'hoten', 'sodt', 'ngvl']


class HoadonSerializer(KhoaChinhReadOnlySerializer):
    """Serializer cho bảng HOADON: khóa read-only SOHD khi cập nhật."""

    truong_khoa_chinh = ('sohd',)

    class Meta:
        model = Hoadon
        fields = ['sohd', 'nghd', 'manv', 'makh', 'trigia']


class CthdSerializer(KhoaChinhReadOnlySerializer):
    """
    Serializer cho bảng CTHD (khóa kép SOHD + MASP):
    - Tắt UniqueValidator mặc định trên SOHD để 1 hóa đơn có thể chứa nhiều mã sản phẩm khác nhau.
    - Khóa read-only cả (sohd, masp) khi sửa và dùng bulk_create / cap_nhat_so_luong an toàn theo khóa kép.
    """

    truong_khoa_chinh = ('sohd', 'masp')
    sl = serializers.IntegerField(min_value=1)

    class Meta:
        model = Cthd
        fields = ['sohd', 'masp', 'sl']
        extra_kwargs = {
            'sohd': {'validators': []},
            'masp': {'required': True, 'allow_blank': False, 'allow_null': False},
        }

    def create(self, validated_data):
        """Thêm 1 dòng CTHD bằng bulk_create để tránh lỗi ORM trên bảng không có cột id riêng."""
        return Cthd.objects.bulk_create([Cthd(**validated_data)])[0]

    def update(self, instance, validated_data):
        """Cập nhật số lượng an toàn theo đúng cặp khóa kép (sohd, masp)."""
        so_luong_moi = validated_data.get('sl', instance.sl)
        instance.cap_nhat_so_luong(so_luong_moi)
        return instance


class TaikhoanSerializer(KhoaChinhReadOnlySerializer):
    """
    Serializer quản trị bảng TAIKHOAN:
    - Ẩn hoàn toàn matkhau ở response (write_only=True), bắt buộc nhập khi tạo mới.
    - Chuẩn hóa vai trò về 'ADMIN' hoặc 'USER' và băm mật khẩu thông qua Taikhoan.dat_mat_khau().
    """

    truong_khoa_chinh = ('matk',)
    matkhau = serializers.CharField(write_only=True, min_length=8, required=False)
    makh = serializers.PrimaryKeyRelatedField(
        queryset=Khachhang.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Taikhoan
        fields = ['matk', 'tendn', 'matkhau', 'makh', 'vaitro', 'trangthai']
        read_only_fields = ['matk']

    def validate(self, attrs):
        """Bắt buộc truyền mật khẩu khi tạo tài khoản mới; cho phép bỏ qua khi cập nhật nếu không đổi mật khẩu."""
        if self.instance is None and not attrs.get('matkhau'):
            raise serializers.ValidationError({'matkhau': 'Mật khẩu là bắt buộc khi tạo tài khoản mới'})
        return attrs

    def validate_vaitro(self, value):
        """Chuẩn hóa in hoa và chỉ chấp nhận 2 vai trò hợp lệ: ADMIN hoặc USER."""
        value = value.strip().upper()
        if value not in Taikhoan.CAC_VAI_TRO_HOP_LE:
            raise serializers.ValidationError("Vai trò chỉ nhận 'ADMIN' hoặc 'USER'")
        return value

    def create(self, validated_data):
        """Tạo tài khoản mới và ủy quyền băm mật khẩu cho phương thức đóng gói trên Model."""
        raw_pw = validated_data.pop('matkhau')
        tai_khoan = Taikhoan(**validated_data)
        tai_khoan.dat_mat_khau(raw_pw)
        tai_khoan.save()
        return tai_khoan

    def update(self, instance, validated_data):
        """Cập nhật thông tin tài khoản; nếu có gửi matkhau mới thì băm lại trước khi lưu."""
        raw_pw = validated_data.pop('matkhau', None)
        if raw_pw:
            instance.dat_mat_khau(raw_pw)
        return super().update(instance, validated_data)


# ==================== INPUT SERIALIZER CHO LẬP & CẬP NHẬT HÓA ĐƠN ====================
class CthdItemInputSerializer(serializers.Serializer):
    """Kiểm tra hợp lệ từng dòng mặt hàng (masp, sl >= 1) trong payload lập/sửa hóa đơn."""

    masp = serializers.CharField(max_length=4)
    sl = serializers.IntegerField(min_value=1)

    def validate_masp(self, value: str) -> str:
        ma = value.strip()
        if not ma:
            raise serializers.ValidationError('Mã sản phẩm không được để trống')
        return ma


class BaseHoaDonInputSerializer(serializers.Serializer):
    """Lớp cha dùng chung cho payload lập/cập nhật hóa đơn, hỗ trợ nhận cả key 'cthd' hoặc 'san_pham'."""

    makh = serializers.CharField(max_length=4, required=False, allow_blank=True, allow_null=True)
    manv = serializers.CharField(max_length=4, required=False, allow_blank=True, allow_null=True)
    nghd = serializers.DateField(required=False)

    def to_internal_value(self, data):
        """Tự động ánh xạ alias 'san_pham' sang 'cthd' nếu client gửi theo tên cũ."""
        if isinstance(data, Mapping) and 'cthd' not in data and 'san_pham' in data:
            du_lieu = data.copy() if hasattr(data, 'copy') else dict(data)
            du_lieu['cthd'] = du_lieu['san_pham']
            data = du_lieu
        return super().to_internal_value(data)


class LapHoaDonSerializer(BaseHoaDonInputSerializer):
    """Serializer đầu vào cho POST /api/hoadon/ (bắt buộc có ít nhất 1 dòng hàng trong cthd)."""

    cthd = CthdItemInputSerializer(many=True, allow_empty=False)


class CapNhatHoaDonSerializer(BaseHoaDonInputSerializer):
    """Serializer đầu vào cho PUT/PATCH /api/hoadon/<SOHD>/ (cthd là tùy chọn; nếu gửi phải khác rỗng)."""

    cthd = CthdItemInputSerializer(many=True, required=False, allow_empty=False)


# ==================== INPUT SERIALIZER ĐỔI MẬT KHẨU CÁ NHÂN ====================
class DoiMatKhauSerializer(serializers.Serializer):
    """Serializer kiểm tra đầu vào cho PATCH /api/auth/me/ (tự đổi mật khẩu tài khoản hiện tại)."""

    matkhau_cu = serializers.CharField(write_only=True)
    matkhau_moi = serializers.CharField(write_only=True, min_length=8)
