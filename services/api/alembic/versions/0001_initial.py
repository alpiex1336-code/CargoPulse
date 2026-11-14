"""Initial tenant-scoped immutable recovery storage contract."""

from alembic import op
from cargopulse_api.tables import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    # Development only. Production rollback restores an encrypted backup into a
    # separate database; immutable decisions must not be destroyed in-place.
    Base.metadata.drop_all(bind=op.get_bind())
