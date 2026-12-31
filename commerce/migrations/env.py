
from logging.config import fileConfig

from alembic import context

from commerce.config import get_settings
from commerce.database import Base, engine
from commerce.models import Customer
from commerce.models.product import Product
from commerce.models.inventory import Inventory
from commerce.models.order import Order
from commerce.models.order_item import OrderItem
from commerce.models.order_status_history import OrderStatusHistory
from commerce.models import Payment, PaymentStatusHistory
from commerce.models import Shipment, ShipmentStatusHistory
from commerce.models import ReturnRequest, Refund
from commerce.models import User

config = context.config

if config.config_file_name is not None:

    fileConfig(
        config.config_file_name
    )


# Importing the model registers it with Base.metadata.
registered_models = (Customer,)

target_metadata = Base.metadata


def run_migrations_offline() -> None:

    settings = get_settings()

    context.configure(
        url=settings.database_url.get_secret_value(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={
            "paramstyle": "named"
        },
        compare_type=True,
    )

    with context.begin_transaction():

        context.run_migrations()


def run_migrations_online() -> None:

    try:

        with engine.connect() as connection:

            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )

            with context.begin_transaction():

                context.run_migrations()

    finally:

        engine.dispose()


if context.is_offline_mode():

    run_migrations_offline()

else:

    run_migrations_online()
