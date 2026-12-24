
from db_config import get_db_connection

products = [
    (
        1,
        "JLab JBuds Lux ANC Headphones",
        "Electronics",
        3999,
        "headphones.jpg",
        "Wireless over-ear headphones with active noise cancellation."
    ),
    (
        2,
        "Noise ColorFit Icon 4",
        "Electronics",
        1799,
        "smartwatch.png",
        "A stylish smartwatch for your everyday activities."
    ),
    (
        3,
        "Bata North Star Sneakers",
        "Fashion",
        1150,
        "sneakers.jpg",
        "Comfortable everyday sneakers from North Star."
    ),
    (
        4,
        "Quechua 30L Hiking Backpack",
        "Fashion",
        3499,
        "backpack.png",
        "A practical backpack for travel and outdoor activities."
    ),
    (
        5,
        "Hyphen Glow On The Go Kit",
        "Beauty",
        1043,
        "skincare.png",
        "A skincare combination for your daily routine."
    ),
    (
        6,
        "Rasdion LED Desk Lamp",
        "Home & Living",
        1507,
        "desk_lamp.png",
        "Rechargeable desk lamp with adjustable lighting modes."
    ),
    (
        7,
        "Zebronics Sonic Pod 15",
        "Electronics",
        699,
        "speaker.png",
        "Portable Bluetooth speaker with RGB lighting."
    ),
    (
        8,
        "SYGA Women's Handbag",
        "Fashion",
        359,
        "handbag.png",
        "A stylish handbag for everyday use."
    )
]

connection = get_db_connection()

if connection:
    try:
        cursor = connection.cursor()

        query = """
            INSERT INTO products
            (id, name, category, price, image, description)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                category = VALUES(category),
                price = VALUES(price),
                image = VALUES(image),
                description = VALUES(description)
        """

        cursor.executemany(query, products)
        connection.commit()

        print("Successfully inserted/updated all products!")

        cursor.execute("SELECT * FROM products")

        print("\nProducts stored in MySQL:")

        for product in cursor.fetchall():
            print(product)

    except Exception as e:
        connection.rollback()
        print("Error inserting products:", e)

    finally:
        cursor.close()
        connection.close()

else:
    print("Database connection failed!")
