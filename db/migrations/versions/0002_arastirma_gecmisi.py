"""Araştırma geçmişi: research_sessions'a başlık, not, yöntem, derinlik, sonuç ve süre alanları

Revision ID: 0002
Revises: 0001
"""
from alembic import op

from db.sql_calistir import dosya_oku

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _calistir(dosya: str) -> None:
    baglanti = op.get_bind()
    for deyim in dosya_oku(dosya):
        baglanti.exec_driver_sql(deyim)


def upgrade() -> None:
    _calistir("0002_arastirma_gecmisi.sql")


def downgrade() -> None:
    _calistir("0002_arastirma_gecmisi_geri.sql")
