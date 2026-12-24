
from db_config import get_db_connection
from werkzeug.security import generate_password_hash
from getpass import getpass
import mysql.connector

print("\n===== ShopEase Admin Account Setup =====\n")

name = input("Enter admin name: ").strip()
email = input("Enter admin email: ").strip().lower()

if not name or not email:
    print("Name and email are required.")
    raise SystemExit

password = getpass("Create admin password: ")
confirm_password = getpass("Confirm admin password: ")

if len(password) < 8:
    print("Password must contain at least 8 characters.")
    raise SystemExit

if password != confirm_password:
    print("Passwords do not match.")
    raise SystemExit

connection = get_db_connection()

if connection is None:
    print("Could not connect to the database.")
    raise SystemExit

cursor = connection.cursor()

try:
    hashed_password = generate_password_hash(password)

    cursor.execute(
        """
        INSERT INTO admins (name, email, password)
        VALUES (%s, %s, %s)
        """,
        (name, email, hashed_password)
    )

    connection.commit()

    print("\nAdmin account created successfully!")

except mysql.connector.IntegrityError:
    connection.rollback()
    print("\nThis admin email already exists.")

except Exception as e:
    connection.rollback()
    print("\nError creating admin:", e)

finally:
    cursor.close()
    connection.close()
