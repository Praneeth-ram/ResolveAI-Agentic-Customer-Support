
import psycopg

from support.config import get_settings as get_support_settings
from commerce.config import get_settings as get_commerce_settings


def check_connection(
    service_name: str,
    database_url: str,
) -> bool:

    connection_url = database_url.replace(
        "postgresql+psycopg://",
        "postgresql://",
        1,
    )

    try:
        with psycopg.connect(
            connection_url,
            connect_timeout=5,
        ) as connection:

            with connection.cursor() as cursor:

                cursor.execute(
                    "SELECT current_database(), current_user"
                )

                database_name, username = cursor.fetchone()

                print(f"{service_name}: CONNECTED")
                print(f"Database: {database_name}")
                print(f"User: {username}")
                print("-" * 40)

                return True

    except psycopg.Error as error:

        print(f"{service_name}: CONNECTION FAILED")
        print(f"Error type: {type(error).__name__}")

        return False


def main():

    support_settings = get_support_settings()
    commerce_settings = get_commerce_settings()

    support_connected = check_connection(
        "ResolveAI",
        support_settings.database_url.get_secret_value(),
    )

    commerce_connected = check_connection(
        "NovaCart",
        commerce_settings.database_url.get_secret_value(),
    )

    if not (support_connected and commerce_connected):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
