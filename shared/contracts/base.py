"""Lop nen cho moi hop dong du lieu trao doi giua cac service.

Theo phan cong trong docs/KE-HOACH-NHOM-2.md, file nay thuoc quyen cua A.
B tao san khung hop le o CP0 de khong chan tien do; A tiep quan va mo rong
(gold.py, documents.py, pipeline.py) tren cung lop `Contract` nay.
"""

from pydantic import BaseModel, ConfigDict


class Contract(BaseModel):
    """Cam truong thua, kiem kieu nghiem ngat, cat khoang trang dau/cuoi chuoi."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
