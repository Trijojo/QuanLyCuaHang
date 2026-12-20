from collections.abc import Mapping
from rest_framework import serializers

from .models import Cthd, Hoadon, Khachhang, Nhanvien, Sanpham, Taikhoan


# ==================== LỚP CHA SERIALIZER (INHERITANCE & ENCAPSULATION) ====================
class KhoaChinhReadOnlySerializer(serializers.ModelSerializer):
    """
    Lớp cha trừu tượng bảo vệ khóa chính (đơn hoặc kép) ở chế độ read-only khi cập nhật,
    đồng thời vẫn cho phép nhập khóa chính khi tạo mới bản ghi.
    """

    truong_khoa_chinh: tuple[str, ...] | str | None = None

    def _lay_danh_sach_khoa_chinh(self) -> tuple[str, ...]:
        if isinstance(self.truong_khoa_chinh, str):
            return (self.truong_khoa_chinh,)
        if self.truong_khoa_chinh:
            return tuple(self.truong_khoa_chinh)
        meta = getattr(self, 'Meta', None)
        model = getattr(meta, 'model', None)
        pk_field = getattr(getattr(model, '_meta', None), 'pk', None)
        return (pk_field.name,) if pk_field else ()

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            for ten_truong in self._lay_danh_sach_khoa_chinh():
                if ten_truong in fields:
                    fields[ten_truong].read_only = True
        return fields

    def update(self, instance, validated_data):
        for ten_truong in self._lay_danh_sach_khoa_chinh():
            validated_data.pop(ten_truong, None)
        return super().update(instance, validated_data)


# ==================== CÁC MODEL SERIALIZER CON ====================
class SanPhamSerializer(KhoaChinhReadOnlySerializer):
    truong_khoa_chinh = ('masp',)

    class Meta:
        model = Sanpham
        fields = ['masp', 'tensp', 'dvt', 'nuocsx', 'gia']

    def validate_gia(self, value):
        if value <= 0:
            raise serializers.ValidationError('Giá phải lớn hơn 0')
        return value


class KhachHangSerializer(KhoaChinhReadOnlySerializer):
    truong_khoa_chinh = ('makh',)

    class Meta:
        model = Khachhang
        fields = ['makh', 'hoten', 'dchi', 'sodt', 'ngsinh', 'ngdk', 'doanhso']

    def validate_doanhso(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError('Doanh số không được âm')
        return value


class NhanvienSerializer(KhoaChinhReadOnlySerializer):
    truong_khoa_chinh = ('manv',)

    class Meta:
        model = Nhanvien
        fields = ['manv', 'hoten', 'sodt', 'ngvl']


class HoadonSerializer(KhoaChinhReadOnlySerializer):
    truong_khoa_chinh = ('sohd',)

    class Meta:
        model = Hoadon
        fields = ['sohd', 'nghd', 'manv', 'makh', 'trigia']


class CthdSerializer(KhoaChinhReadOnlySerializer):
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
        return Cthd.objects.bulk_create([Cthd(**validated_data)])[0]

    def update(self, instance, validated_data):
        so_luong_moi = validated_data.get('sl', instance.sl)
        instance.cap_nhat_so_luong(so_luong_moi)
        return instance


class TaikhoanSerializer(KhoaChinhReadOnlySerializer):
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
        if self.instance is None and not attrs.get('matkhau'):
            raise serializers.ValidationError({'matkhau': 'Mật khẩu là bắt buộc khi tạo tài khoản mới'})
        return attrs

    def validate_vaitro(self, value):
        value = value.strip().upper()
        if value not in Taikhoan.CAC_VAI_TRO_HOP_LE:
            raise serializers.ValidationError("Vai trò chỉ nhận 'ADMIN' hoặc 'USER'")
        return value

    def create(self, validated_data):
        raw_pw = validated_data.pop('matkhau')
        tai_khoan = Taikhoan(**validated_data)
        tai_khoan.dat_mat_khau(raw_pw)
        tai_khoan.save()
        return tai_khoan

    def update(self, instance, validated_data):
        raw_pw = validated_data.pop('matkhau', None)
        if raw_pw:
            instance.dat_mat_khau(raw_pw)
        return super().update(instance, validated_data)


# ==================== INPUT SERIALIZER CHO LẬP & CẬP NHẬT HÓA ĐƠN ====================
class CthdItemInputSerializer(serializers.Serializer):
    masp = serializers.CharField(max_length=4)
    sl = serializers.IntegerField(min_value=1)

    def validate_masp(self, value: str) -> str:
        ma = value.strip()
        if not ma:
            raise serializers.ValidationError('Mã sản phẩm không được để trống')
        return ma


class BaseHoaDonInputSerializer(serializers.Serializer):
    makh = serializers.CharField(max_length=4, required=False, allow_blank=True, allow_null=True)
    manv = serializers.CharField(max_length=4, required=False, allow_blank=True, allow_null=True)
    nghd = serializers.DateField(required=False)

    def to_internal_value(self, data):
        if isinstance(data, Mapping) and 'cthd' not in data and 'san_pham' in data:
            du_lieu = data.copy() if hasattr(data, 'copy') else dict(data)
            du_lieu['cthd'] = du_lieu['san_pham']
            data = du_lieu
        return super().to_internal_value(data)


class LapHoaDonSerializer(BaseHoaDonInputSerializer):
    cthd = CthdItemInputSerializer(many=True, allow_empty=False)


class CapNhatHoaDonSerializer(BaseHoaDonInputSerializer):
    cthd = CthdItemInputSerializer(many=True, required=False, allow_empty=False)
