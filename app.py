
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from db_config import get_db_connection
from decimal import Decimal
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from flask import send_file
import os
import traceback

app = Flask(__name__)
app.secret_key = "shopease-development-secret-key"


# ==============================
# CUSTOMER FUNCTIONS
# ==============================

def get_products():
    connection = get_db_connection()

    if connection is None:
        return []

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("""
            SELECT id, name, category, price, image, description
            FROM products
            WHERE is_active = TRUE
            ORDER BY id
        """)
        products = cursor.fetchall()
        cursor.close()
        return products

    except Exception as e:
        print("Error fetching products:", e)
        return []

    finally:
        connection.close()


def get_cart_count():
    cart = session.get("cart", {})
    return sum(cart.values())


@app.context_processor
def inject_cart_count():
    return {"cart_count": get_cart_count()}


# ==============================
# LOGIN PROTECTION
# ==============================

@app.before_request
def require_login():
    allowed_endpoints = [
        "login",
        "register",
        "admin_login",
        "static",
        "home",
        "product_list",
        "product_details",
        "generate_invoice"
    ]

    if request.endpoint in allowed_endpoints:
        return None

    if request.endpoint and (
        request.endpoint.startswith("admin_")
        or request.endpoint == "export_sales"
    ):
        return None

    if "user_id" not in session:
        return redirect(url_for("login"))

# ==============================
# CUSTOMER HOME AND PRODUCTS
# ==============================

@app.route("/")
def home():
    products = get_products()
    return render_template("index.html", products=products[:4])


@app.route("/products")
def product_list():
    search_query = request.args.get("search", "").strip().lower()
    products = get_products()

    filtered_products = [
        product for product in products
        if search_query in product["name"].lower()
        or search_query in product["category"].lower()
    ]

    return render_template(
        "products.html",
        products=filtered_products,
        search_query=search_query
    )

@app.route("/product/<int:product_id>")
def product_details(product_id):

    products = get_products()

    product = next(
        (item for item in products if item["id"] == product_id),
        None
    )

    if product is None:
        flash("Product not found.")
        return redirect(url_for("product_list"))

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("product_list"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT
                r.id,
                r.rating,
                r.review_text,
                r.created_at,
                u.name AS customer_name
            FROM reviews r
            JOIN users u ON r.user_id = u.id
            WHERE r.product_id = %s
            ORDER BY r.created_at DESC
            """,
            (product_id,)
        )

        reviews = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                AVG(rating) AS average_rating,
                COUNT(*) AS total_reviews
            FROM reviews
            WHERE product_id = %s
            """,
            (product_id,)
        )

        rating_summary = cursor.fetchone()

        return render_template(
            "product_details.html",
            product=product,
            reviews=reviews,
            average_rating=rating_summary["average_rating"] or 0,
            total_reviews=rating_summary["total_reviews"]
        )

    finally:
        cursor.close()
        connection.close()
# ==============================
# SHOPPING CART
# ==============================

@app.route("/add_to_cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    products = get_products()

    product = next(
        (item for item in products if item["id"] == product_id),
        None
    )

    if product is None:
        return redirect(url_for("product_list"))

    cart = session.get("cart", {})
    product_key = str(product_id)

    cart[product_key] = cart.get(product_key, 0) + 1
    session["cart"] = cart

    return redirect(request.referrer or url_for("product_list"))


# ==============================
# CUSTOMER WISHLIST
# ==============================

@app.route("/wishlist")
def wishlist():

    user_id = session.get("user_id")

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("home"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT p.id, p.name, p.category, p.price,
                   p.image, p.description
            FROM wishlist w
            JOIN products p ON w.product_id = p.id
            WHERE w.user_id = %s AND p.is_active = TRUE
            ORDER BY w.created_at DESC
            """,
            (user_id,)
        )

        products = cursor.fetchall()

        return render_template(
            "wishlist.html",
            products=products
        )

    finally:
        cursor.close()
        connection.close()


@app.route("/wishlist")

def add_review(product_id):

    if not session.get("user_id"):
        flash("Please login to submit a review.")
        return redirect(url_for("login"))

    rating = request.form.get("rating", type=int)
    review_text = request.form.get("review_text", "").strip()

    if rating is None or rating < 1 or rating > 5:
        flash("Please select a rating between 1 and 5.")
        return redirect(url_for("product_details", product_id=product_id))

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("product_details", product_id=product_id))

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO reviews (user_id, product_id, rating, review_text)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                rating = VALUES(rating),
                review_text = VALUES(review_text)
            """,
            (session["user_id"], product_id, rating, review_text)
        )

        connection.commit()
        flash("Your review has been submitted successfully!")

    except Exception as e:
        connection.rollback()
        print("Review submission error:", e)
        flash("Unable to submit your review.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("product_details", product_id=product_id))



@app.route("/add_to_wishlist/<int:product_id>", methods=["POST"])
def add_to_wishlist(product_id):

    user_id = session.get("user_id")

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("product_list"))

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT id FROM products
            WHERE id = %s AND is_active = TRUE
            """,
            (product_id,)
        )

        if cursor.fetchone() is None:
            flash("Product not found.")
            return redirect(url_for("product_list"))

        cursor.execute(
            """
            INSERT IGNORE INTO wishlist (user_id, product_id)
            VALUES (%s, %s)
            """,
            (user_id, product_id)
        )

        connection.commit()
        flash("Product added to your wishlist!")

    except Exception as e:
        connection.rollback()
        print("Wishlist error:", e)
        flash("Unable to add product to wishlist.")

    finally:
        cursor.close()
        connection.close()

    return redirect(request.referrer or url_for("product_list"))


@app.route("/remove_from_wishlist/<int:product_id>", methods=["POST"])
def remove_from_wishlist(product_id):

    user_id = session.get("user_id")

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("wishlist"))

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            DELETE FROM wishlist
            WHERE user_id = %s AND product_id = %s
            """,
            (user_id, product_id)
        )

        connection.commit()
        flash("Product removed from wishlist.")

    except Exception as e:
        connection.rollback()
        print("Remove wishlist error:", e)
        flash("Unable to remove product.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("wishlist"))


@app.route("/wishlist_to_cart/<int:product_id>", methods=["POST"])
def wishlist_to_cart(product_id):

    user_id = session.get("user_id")

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("wishlist"))

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT p.id
            FROM wishlist w
            JOIN products p ON w.product_id = p.id
            WHERE w.user_id = %s
              AND w.product_id = %s
              AND p.is_active = TRUE
            """,
            (user_id, product_id)
        )

        product = cursor.fetchone()

        if product is None:
            flash("Product not found in your wishlist.")
            return redirect(url_for("wishlist"))

        cursor.execute(
            """
            DELETE FROM wishlist
            WHERE user_id = %s AND product_id = %s
            """,
            (user_id, product_id)
        )

        connection.commit()

        cart = session.get("cart", {})
        product_key = str(product_id)

        cart[product_key] = cart.get(product_key, 0) + 1
        session["cart"] = cart

        flash("Product moved to your cart!")

    except Exception as e:
        connection.rollback()
        print("Wishlist to cart error:", e)
        flash("Unable to move product to cart.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("wishlist"))


# ==============================
# SHOPPING CART
# ==============================

@app.route("/cart")
def cart():
    cart_data = session.get("cart", {})
    products = get_products()

    cart_items = []
    total = Decimal("0.00")

    for product in products:
        quantity = cart_data.get(str(product["id"]), 0)

        if quantity > 0:
            subtotal = product["price"] * quantity

            cart_items.append({
                **product,
                "quantity": quantity,
                "subtotal": subtotal
            })

            total += subtotal

    return render_template(
        "cart.html",
        cart_items=cart_items,
        total=total
    )


@app.route("/update_cart/<int:product_id>", methods=["POST"])
def update_cart(product_id):
    action = request.form.get("action")
    cart = session.get("cart", {})
    product_key = str(product_id)

    if product_key in cart:
        if action == "increase":
            cart[product_key] += 1

        elif action == "decrease":
            cart[product_key] -= 1

            if cart[product_key] <= 0:
                cart.pop(product_key)

    session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/remove_from_cart/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):
    cart = session.get("cart", {})
    cart.pop(str(product_id), None)
    session["cart"] = cart

    return redirect(url_for("cart"))


# ==============================
# CUSTOMER REGISTRATION
# ==============================

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("Please fill in all fields.")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)
        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("register"))

        cursor = connection.cursor()

        try:
            cursor.execute(
                """
                INSERT INTO users (name, email, password)
                VALUES (%s, %s, %s)
                """,
                (name, email, hashed_password)
            )

            connection.commit()
            flash("Registration successful! Please login.")
            return redirect(url_for("login"))

        except Exception as e:
            connection.rollback()

            if getattr(e, "errno", None) == 1062:
                flash("This email is already registered.")
            else:
                print("Registration error:", e)
                flash("Unable to register. Please try again.")

            return redirect(url_for("register"))

        finally:
            cursor.close()
            connection.close()

    return render_template("register.html")


# ==============================
# CUSTOMER LOGIN AND LOGOUT
# ==============================

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("login"))

        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute(
                """
                SELECT id, name, email, password
                FROM users
                WHERE email = %s
                """,
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user["password"], password):
                session.clear()
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]

                flash("Login successful! Welcome to ShopEase.")
                return redirect(url_for("home"))

            flash("Invalid email or password.")
            return redirect(url_for("login"))

        finally:
            cursor.close()
            connection.close()

    return render_template("login.html")

@app.route("/profile", methods=["GET", "POST"])
def profile():
    if not session.get("user_id"):
        flash("Please login to view your profile.")
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("home"))

    cursor = connection.cursor(dictionary=True)

    try:
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()

            if not name or not email:
                flash("Name and email are required.")
                return redirect(url_for("profile"))

            if phone and (not phone.isdigit() or len(phone) != 10):
                flash("Please enter a valid 10-digit phone number.")
                return redirect(url_for("profile"))

            cursor.execute(
                """
                UPDATE users
                SET name = %s, email = %s, phone = %s
                WHERE id = %s
                """,
                (name, email, phone or None, session["user_id"])
            )

            connection.commit()

            session["user_name"] = name
            flash("Profile updated successfully!")
            return redirect(url_for("profile"))

        cursor.execute(
            """
            SELECT id, name, email, phone
            FROM users
            WHERE id = %s
            """,
            (session["user_id"],)
        )

        user = cursor.fetchone()

        if user is None:
            session.clear()
            flash("Please login again.")
            return redirect(url_for("login"))

        return render_template("profile.html", user=user)

    except Exception as e:
        connection.rollback()
        print("Profile error:", e)

        if getattr(e, "errno", None) == 1062:
            flash("This email is already registered.")
        else:
            flash("Unable to update profile.")

        return redirect(url_for("profile"))

    finally:
        cursor.close()
        connection.close()


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out successfully.")
    return redirect(url_for("home"))


# ==============================
# CHECKOUT
# ==============================

@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    cart_data = session.get("cart", {})

    if not cart_data:
        flash("Your shopping cart is empty.")
        return redirect(url_for("product_list"))

    products = get_products()
    cart_items = []
    total = Decimal("0.00")

    for product in products:
        quantity = cart_data.get(str(product["id"]), 0)

        if quantity > 0:
            subtotal = product["price"] * quantity

            cart_items.append({
                **product,
                "quantity": quantity,
                "subtotal": subtotal
            })

            total += subtotal

    if not cart_items:
        flash("Your shopping cart is empty.")
        return redirect(url_for("product_list"))

    if request.method == "POST":
        customer_name = request.form.get(
            "customer_name", ""
        ).strip()

        phone = request.form.get("phone", "").strip()

        delivery_address = request.form.get(
            "delivery_address", ""
        ).strip()
        coupon_code = request.form.get("coupon_code", "").strip().upper()
        discount_amount = Decimal("0.00")    
        final_total = total

        if not customer_name or not delivery_address:
            flash("Please enter all delivery details.")
            return redirect(url_for("checkout"))

        if not phone.isdigit() or len(phone) != 10:
            flash("Please enter a valid 10-digit phone number.")
            return redirect(url_for("checkout"))

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("checkout"))

        cursor = connection.cursor()

        try:
            if coupon_code:
                cursor.execute(
                    """
                    SELECT discount_percent
                    FROM coupons
                    WHERE code = %s
                    AND is_active = TRUE
                    AND (expiry_date IS NULL OR expiry_date >= CURDATE())
                    """,
                    (coupon_code,)
                )

                coupon = cursor.fetchone()

                if not coupon:
                    raise ValueError("Invalid or expired coupon code.")

                discount_percent = Decimal(str(coupon[0]))

                if discount_percent <= 0 or discount_percent > 100:
                    raise ValueError("Invalid coupon discount.")

                discount_amount = (
                    total * discount_percent / Decimal("100")
                ).quantize(Decimal("0.01"))

                final_total = total - discount_amount
            cursor.execute(
                """
                INSERT INTO orders
                (
                    user_id,
                    total_amount,
                    order_status,
                    customer_name,
                    phone,
                    delivery_address,
                    payment_method,
                    coupon_code,
                    discount_amount
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    session["user_id"],
                    final_total,
                    "Pending",
                    customer_name,
                    phone,
                    delivery_address,
                    "Cash on Delivery",
                    coupon_code if coupon_code else None,
                    discount_amount
                )
            )
            order_id = cursor.lastrowid

            for item in cart_items:

                cursor.execute(
                    """
                    UPDATE products
                    SET stock = stock - %s
                    WHERE id = %s
                    AND stock >= %s
                    AND is_active = TRUE
                    """,
                    (
                        item["quantity"],
                        item["id"],
                        item["quantity"]
                    )
                )

                if cursor.rowcount != 1:
                    raise ValueError(
                        f"Insufficient stock for {item['name']}. "
                        "Please update your cart."
                    )
                cursor.execute(
                    """
                    INSERT INTO order_items
                    (
                        order_id,
                        product_id,
                        product_name,
                        quantity,
                        unit_price,
                        subtotal
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        order_id,
                        item["id"],
                        item["name"],
                        item["quantity"],
                        item["price"],
                        item["subtotal"]
                    )
                )
            connection.commit()
            session["cart"] = {}

            return redirect(
                url_for("order_success", order_id=order_id)
            )

        except ValueError as e:
            connection.rollback()
            flash(str(e))

        except Exception as e:
            connection.rollback()
            print("Checkout error:", e)
            flash("Unable to place your order. Please try again.")        
        finally:
            cursor.close()
            connection.close()

    return render_template(
        "checkout.html",
        cart_items=cart_items,
        total=total
    )


# ==============================
# ORDER CONFIRMATION
# ==============================

@app.route("/order_success/<int:order_id>")
def order_success(order_id):
    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("home"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, total_amount, coupon_code, discount_amount
            FROM orders
            WHERE id = %s AND user_id = %s
            """,
            (order_id, session["user_id"])
        )
        order = cursor.fetchone()

        if order is None:
            return redirect(url_for("my_orders"))

        return render_template(
            "order_success.html",
             order_id=order_id,
             order=order
        )
        

    finally:
        cursor.close()
        connection.close()



# ==============================
# CUSTOMER MY ORDERS
# ==============================

@app.route("/my_orders")
def my_orders():

    if not session.get("user_id"):
        flash("Please login to view your orders.")
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("home"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT *
            FROM orders
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (session["user_id"],)
        )

        orders = cursor.fetchall()

        for order in orders:

            cursor.execute(
                """
                SELECT product_name, quantity, unit_price, subtotal
                FROM order_items
                WHERE order_id = %s
                """,
                (order["id"],)
            )

            order["items"] = cursor.fetchall()

            # ORDER TRACKING PROGRESS
            status_steps = [
                "Pending",
                "Processing",
                "Shipped",
                "Delivered"
            ]

            order["status_steps"] = status_steps

            order["current_step"] = (
                status_steps.index(order["order_status"])
                if order["order_status"] in status_steps
                else -1
            )
            

        return render_template(
            "my_orders.html",
            orders=orders
        )

    finally:
        cursor.close()
        connection.close()

@app.route("/cancel_order/<int:order_id>", methods=["POST"])
def cancel_order(order_id):

    if not session.get("user_id"):
        flash("Please login to cancel your order.")
        return redirect(url_for("login"))

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("my_orders"))

    cursor = connection.cursor(dictionary=True)

    try:
        # Check whether the order belongs to the logged-in customer
        cursor.execute(
            """
            SELECT id, order_status
            FROM orders
            WHERE id = %s AND user_id = %s
            """,
            (order_id, session["user_id"])
        )

        order = cursor.fetchone()

        if order is None:
            flash("Order not found.")
            return redirect(url_for("my_orders"))

        if order["order_status"] != "Pending":
            flash("Only pending orders can be cancelled.")
            return redirect(url_for("my_orders"))

        # Restore product stock
        cursor.execute(
            """
            SELECT product_id, quantity
            FROM order_items
            WHERE order_id = %s
            """,
            (order_id,)
        )

        items = cursor.fetchall()

        for item in items:
            cursor.execute(
                """
                UPDATE products
                SET stock = stock + %s
                WHERE id = %s
                """,
                (item["quantity"], item["product_id"])
            )

        # Update order status
        cursor.execute(
            """
            UPDATE orders
            SET order_status = 'Cancelled'
            WHERE id = %s AND user_id = %s
            """,
            (order_id, session["user_id"])
        )

        connection.commit()
        flash("Your order has been cancelled successfully!")

    except Exception as e:
        connection.rollback()
        print("Order cancellation error:", e)
        flash("Unable to cancel your order.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("my_orders"))



# ==============================
# ADMIN AUTHENTICATION
# ==============================

def admin_required(view_function):
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):

        print("ADMIN SESSION:", session.get("admin_id"))

        if "admin_id" not in session:
            print("Admin session not found!")
            return redirect(url_for("admin_login"))

        return view_function(*args, **kwargs)

    return wrapped_view
    
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if "admin_id" in session:
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("admin_login"))

        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute(
                """
                SELECT id, name, email, password
                FROM admins
                WHERE email = %s
                """,
                (email,)
            )

            admin = cursor.fetchone()

            if admin and check_password_hash(
                admin["password"], password
            ):
                session.clear()
                session["admin_id"] = admin["id"]
                session["admin_name"] = admin["name"]

                return redirect(url_for("admin_dashboard"))

            flash("Invalid admin email or password.")

        finally:
            cursor.close()
            connection.close()

    return render_template("admin_login.html")


# ==============================
# ADMIN DASHBOARD
# ==============================


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_login"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT COUNT(*) AS total FROM products"
        )
        total_products = cursor.fetchone()["total"]

        cursor.execute(
            "SELECT COUNT(*) AS total FROM users"
        )
        total_customers = cursor.fetchone()["total"]

        cursor.execute(
            "SELECT COUNT(*) AS total FROM orders"
        )
        total_orders = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COALESCE(SUM(total_amount), 0) AS revenue
            FROM orders
        """)
        total_revenue = cursor.fetchone()["revenue"]

        # FETCH RECENT ORDERS
        cursor.execute("""
            SELECT
                o.id,
                u.name AS customer_name,
                o.created_at,
                o.total_amount,
                o.order_status
            FROM orders o
            JOIN users u ON o.user_id = u.id
            ORDER BY o.created_at DESC
            LIMIT 5
        """)

        recent_orders = cursor.fetchall()

        return render_template(
            "admin_dashboard.html",
            admin_name=session.get("admin_name"),
            total_products=total_products,
            total_customers=total_customers,
            total_orders=total_orders,
            total_revenue=total_revenue,
            recent_orders=recent_orders
        )

    finally:
        cursor.close()
        connection.close()


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_id", None)
    session.pop("admin_name", None)

    flash("Admin logged out successfully.")
    return redirect(url_for("admin_login"))


# ==============================
# ADMIN PRODUCT MANAGEMENT
# ==============================

@app.route("/admin/products")
@admin_required
def admin_products():
    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_dashboard"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT * FROM products ORDER BY id DESC"
        )
        products = cursor.fetchall()

        return render_template(
            "admin_products.html",
            products=products
        )

    finally:
        cursor.close()
        connection.close()


@app.route(
    "/admin/products/edit/<int:product_id>",
    methods=["GET", "POST"]
)
@admin_required
def admin_edit_product(product_id):
    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_products"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT * FROM products WHERE id = %s",
            (product_id,)
        )
        product = cursor.fetchone()

        if product is None:
            flash("Product not found.")
            return redirect(url_for("admin_products"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            category = request.form.get("category", "").strip()
            price = request.form.get("price", "").strip()
            stock = request.form.get("stock", "").strip()
            image = request.form.get("image", "").strip()
            description = request.form.get("description", "").strip()

            if not all([name, category, price, stock, image, description]):
                flash("Please fill in all fields.")
                return redirect(
                    url_for(
                        "admin_edit_product",
                        product_id=product_id
                    )
                )

            try:
                product_price = Decimal(price)

                if (
                    not product_price.is_finite()
                    or product_price <= 0
                    or product_price > Decimal("99999999.99")
                ):
                    raise ValueError("Invalid price")

            except Exception:
                flash("Please enter a valid price.")
                return redirect(
                    url_for(
                        "admin_edit_product",
                        product_id=product_id
                    )
                )
           
            try:
                product_stock = int(stock)
                if product_stock < 0:
                    raise ValueError("Invalid stock")
            except Exception:
                flash("Please enter a valid stock quantity.")
                return redirect(
                    url_for(
                        "admin_edit_product",
                        product_id=product_id
                    )
                )  
            if (
                "/" in image
                or "\\" in image
                or image in [".", ".."]
            ):
                flash("Enter only an image filename.")
                return redirect(
                    url_for(
                        "admin_edit_product",
                        product_id=product_id
                    )
                )

            if not image.lower().endswith(
                (".png", ".jpg", ".jpeg", ".webp")
            ):
                flash("Invalid image format.")
                return redirect(
                    url_for(
                        "admin_edit_product",
                        product_id=product_id
                    )
                )

            image_path = os.path.join(
                app.root_path, "static", "images", image
            )

            if not os.path.isfile(image_path):
                flash("Image file not found in static/images.")
                return redirect(
                    url_for(
                        "admin_edit_product",
                        product_id=product_id
                    )
                )

            cursor.execute(
                """
                UPDATE products
                SET name = %s,
                    category = %s,
                    price = %s,
                    image = %s,
                    description = %s
                WHERE id = %s
                """,
                (
                    name,
                    category,
                    product_price,
                    image,
                    description,
                    product_id
                )
            )

            connection.commit()
            flash("Product updated successfully!")
            return redirect(url_for("admin_products"))

        return render_template(
            "admin_edit_product.html",
            product=product
        )

    finally:
        cursor.close()
        connection.close()


@app.route("/admin/products/add", methods=["GET", "POST"])
@admin_required
def admin_add_product():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        price = request.form.get("price", "").strip()
        image = request.form.get("image", "").strip()
        description = request.form.get("description", "").strip()

        if not all([name, category, price, image, description]):
            flash("Please fill in all fields.")
            return redirect(url_for("admin_add_product"))

        try:
            product_price = Decimal(price)

            if (
                not product_price.is_finite()
                or product_price <= 0
                or product_price > Decimal("99999999.99")
            ):
                raise ValueError("Invalid price")

        except Exception:
            flash("Please enter a valid price.")
            return redirect(url_for("admin_add_product"))
        try:
            product_stock = int(stock)
            if product_stock < 0:
                raise ValueError("Invalid stock")
        except Exception:
            flash("Please enter a valid stock quantity.")
            return redirect(url_for("admin_add_product"))

        if (
            "/" in image
            or "\\" in image
            or image in [".", ".."]
        ):
            flash("Enter only an image filename.")
            return redirect(url_for("admin_add_product"))

        if not image.lower().endswith(
            (".png", ".jpg", ".jpeg", ".webp")
        ):
            flash("Only PNG, JPG, JPEG and WEBP images are allowed.")
            return redirect(url_for("admin_add_product"))

        image_path = os.path.join(
            app.root_path, "static", "images", image
        )

        if not os.path.isfile(image_path):
            flash("Image file not found in static/images.")
            return redirect(url_for("admin_add_product"))

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("admin_add_product"))

        cursor = connection.cursor()

        try:
            cursor.execute(
                """
                INSERT INTO products
                (name, category, price, image, description, is_active)
                VALUES (%s, %s, %s, %s, %s, TRUE)
                """,
                (name, category, product_price, image, description)
            )

            connection.commit()
            flash("Product added successfully!")
            return redirect(url_for("admin_products"))

        except Exception as e:
            connection.rollback()
            print("Add product error:", e)
            flash("Could not add product. Please check the application terminal.")

        finally:
            cursor.close()
            connection.close()

    return render_template("admin_add_product.html")


@app.route(
    "/admin/products/deactivate/<int:product_id>",
    methods=["POST"]
)
@admin_required
def admin_deactivate_product(product_id):
    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_products"))

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            UPDATE products
            SET is_active = FALSE
            WHERE id = %s
            """,
            (product_id,)
        )

        connection.commit()
        flash("Product deactivated successfully.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("admin_products"))


# ==============================
# ADMIN ORDER MANAGEMENT
# ==============================

@app.route("/admin/orders")
@admin_required
def admin_orders():
    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_dashboard"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM orders
            ORDER BY created_at DESC
        """)

        orders = cursor.fetchall()

        for order in orders:
            cursor.execute("""
                SELECT product_name, quantity, unit_price, subtotal
                FROM order_items
                WHERE order_id = %s
            """, (order["id"],))

            order["items"] = cursor.fetchall()

        return render_template(
            "admin_orders.html",
            orders=orders
        )

    finally:
        cursor.close()
        connection.close()


@app.route(
    "/admin/orders/update/<int:order_id>",
    methods=["POST"]
)
@admin_required
def admin_update_order_status(order_id):
    allowed_statuses = [
        "Pending",
        "Processing",
        "Shipped",
        "Delivered",
        "Cancelled"
    ]

    new_status = request.form.get(
        "order_status", ""
    ).strip()

    if new_status not in allowed_statuses:
        flash("Invalid order status.")
        return redirect(url_for("admin_orders"))

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_orders"))

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            UPDATE orders
            SET order_status = %s
            WHERE id = %s
            """,
            (new_status, order_id)
        )

        if cursor.rowcount == 0:
            flash("Order not found.")
        else:
            connection.commit()
            flash("Order status updated successfully!")

    except Exception as e:
        connection.rollback()
        print("Order update error:", e)
        flash("Could not update order status.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("admin_orders"))

@app.route("/admin/orders/details/<int:order_id>")
@admin_required
def admin_order_details(order_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_orders"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT o.*, u.name AS customer_name
            FROM orders o
            JOIN users u ON o.user_id = u.id
            WHERE o.id = %s
        """, (order_id,))

        order = cursor.fetchone()

        if order is None:
            flash("Order not found.")
            return redirect(url_for("admin_orders"))

        cursor.execute("""
            SELECT product_name, quantity, unit_price, subtotal
            FROM order_items
            WHERE order_id = %s
        """, (order_id,))

        order_items = cursor.fetchall()

        return render_template(
            "admin_order_details.html",
            order=order,
            order_items=order_items
        )

    finally:
        cursor.close()
        connection.close()

@app.route("/admin/orders/invoice/<int:order_id>")
@admin_required
def generate_invoice(order_id):

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_orders"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT o.*, u.name AS customer_name
            FROM orders o
            JOIN users u ON o.user_id = u.id
            WHERE o.id = %s
        """, (order_id,))

        order = cursor.fetchone()

        if order is None:
            flash("Order not found.")
            return redirect(url_for("admin_orders"))

        cursor.execute("""
            SELECT product_name, quantity, unit_price, subtotal
            FROM order_items
            WHERE order_id = %s
        """, (order_id,))

        items = cursor.fetchall()

        # Create PDF in memory
        buffer = BytesIO()

        pdf = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=20 * mm,
            leftMargin=20 * mm,
            topMargin=30 * mm,
            bottomMargin=20 * mm
        )

        styles = getSampleStyleSheet()
        elements = []

        elements.append(
            Paragraph(
                "ShopEase",
                styles["Title"]
            )
        )

        elements.append(
            Paragraph(
                "Your One-Stop Shopping Destination",
                styles["Normal"]
            )
        )

        elements.append(Spacer(1, 15))

        elements.append(
            Paragraph(
                "TAX INVOICE",
                styles["Heading2"]
            )
        )


        elements.append(Spacer(1, 15))

        elements.append(
            Paragraph("<b>Customer Details</b>", styles["Heading2"])
         )

        elements.append(
            Paragraph(
                f"<b>Customer Name:</b> {order['customer_name']}",
                styles["Normal"]
            )
        )

        elements.append(
            Paragraph(
                f"<b>Order ID:</b> #{order['id']}",
                styles["Normal"]
            )
        )
        elements.append(
            Paragraph(
                f"<b>Order Status:</b> {order['order_status']}",
                styles["Normal"]
            )
        )

        elements.append(Spacer(1, 15))

        # Payment Details
        elements.append(
            Paragraph("<b>Payment Details</b>", styles["Heading2"])
        )

        elements.append(
            Paragraph(
                "<b>Payment Method:</b> Cash on Delivery (COD)",
                styles["Normal"]
            )
        )

        elements.append(
            Paragraph(
                "<b>Payment Status:</b> Pending",
                styles["Normal"]
            )
        )

        elements.append(Spacer(1, 20))

        # Product table

                # Product table
        table_data = [
            ["Product", "Quantity", "Unit Price", "Subtotal"]
        ]

        for item in items:
            table_data.append([
                item["product_name"],
                str(item["quantity"]),
                f"Rs. {float(item['unit_price']):.2f}",
                f"Rs. {float(item['subtotal']):.2f}"
            ])

        table_data.append([
            "Total Amount",
            "",
            "",
            f"Rs. {float(order['total_amount']):.2f}"
        ])

        invoice_table = Table(
            table_data,
            colWidths=[75 * mm, 25 * mm, 30 * mm, 35 * mm]
        )

        invoice_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6554d9")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 1), (-1, -1), "CENTER"),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#eeeaff")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
        ]))
        elements.append(Spacer(1, 15))
        elements.append(invoice_table)
        elements.append(Spacer(1, 20))
        elements.append(Spacer(1, 25))

        elements.append(
            Paragraph(
                "<b>Thank you for shopping with ShopEase!</b>",
                styles["Normal"]
            )
        )

        elements.append(Spacer(1, 10))

        elements.append(
            Paragraph(
                "For any queries or support, contact us:",
                styles["Normal"]
            )
        )

        elements.append(Spacer(1, 5))

        elements.append(
            Paragraph(
                "Email: zuwaria43e9@gmail.com",
                styles["Normal"]
            )
        ) 
       
        elements.append(Spacer(1, 10))

        elements.append(
            Paragraph(
                "We appreciate your shopping with us!",
                styles["Normal"]
            )
        )

        # Generate PDF
        pdf.build(elements)

        buffer.seek(0)

        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"ShopEase_Invoice_{order_id}.pdf",
            mimetype="application/pdf"
        )

    finally:
        cursor.close()
        connection.close()
# ==============================
# ADMIN CUSTOMER MANAGEMENT
# ==============================

@app.route("/admin/customers")
@admin_required
def admin_customers():
    search = request.args.get("search", "").strip()

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_dashboard"))

    cursor = connection.cursor(dictionary=True)

    try:
        if search:
            cursor.execute(
                """
                SELECT id, name, email, created_at
                FROM users
                WHERE name LIKE %s OR email LIKE %s
                ORDER BY created_at DESC
                """,
                (f"%{search}%", f"%{search}%")
            )
        else:
            cursor.execute(
                """
                SELECT id, name, email, created_at
                FROM users
                ORDER BY created_at DESC
                """
            )

        customers = cursor.fetchall()

        cursor.execute(
            "SELECT COUNT(*) AS total FROM users"
        )
        total_customers = cursor.fetchone()["total"]

        return render_template(
            "admin_customers.html",
            customers=customers,
            total_customers=total_customers,
            search=search
        )

    finally:
        cursor.close()
        connection.close()


# ==============================
# ADMIN SALES ANALYTICS
# ==============================

@app.route("/admin/analytics")
@admin_required
def admin_analytics():
    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_dashboard"))

    cursor = connection.cursor(dictionary=True)

    try:
        # Total revenue excluding cancelled orders
        cursor.execute("""
            SELECT COALESCE(SUM(total_amount), 0) AS total_revenue
            FROM orders
            WHERE order_status != 'Cancelled'
        """)
        total_revenue = cursor.fetchone()["total_revenue"]

        # Total orders
        cursor.execute("""
            SELECT COUNT(*) AS total_orders
            FROM orders
        """)
        total_orders = cursor.fetchone()["total_orders"]

        # Total customers
        cursor.execute("""
            SELECT COUNT(*) AS total_customers
            FROM users
        """)
        total_customers = cursor.fetchone()["total_customers"]

        # Monthly sales
        # Group by a year-month key and aggregate the displayed date.
        cursor.execute("""
            SELECT
                DATE_FORMAT(MIN(created_at), '%b %Y') AS month,
                SUM(total_amount) AS revenue
            FROM orders
            WHERE order_status != 'Cancelled'
              AND created_at >= DATE_SUB(CURDATE(), INTERVAL 6 MONTH)
            GROUP BY DATE_FORMAT(created_at, '%Y-%m')
            ORDER BY MIN(created_at)
        """)
        monthly_sales = cursor.fetchall()

        # Daily sales
        # Aggregate created_at before formatting the displayed date.
        cursor.execute("""
            SELECT
                DATE_FORMAT(MIN(created_at), '%d %b') AS day,
                SUM(total_amount) AS revenue
            FROM orders
            WHERE order_status != 'Cancelled'
              AND created_at >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)
            GROUP BY DATE(created_at)
            ORDER BY MIN(created_at)
        """)
        daily_sales = cursor.fetchall()

        # Best-selling products
        cursor.execute("""
            SELECT
                order_items.product_name,
                SUM(order_items.quantity) AS total_sold
            FROM order_items
            INNER JOIN orders
                ON order_items.order_id = orders.id
            WHERE orders.order_status != 'Cancelled'
            GROUP BY order_items.product_name
            ORDER BY total_sold DESC
            LIMIT 5
        """)
        best_selling_products = cursor.fetchall()
        
        # Prepare data for best-selling products chart
        product_chart_labels = [
            product["product_name"]
            for product in best_selling_products
        ]

        product_chart_values = [
            int(product["total_sold"])
            for product in best_selling_products
        ]


        # Order status statistics
        cursor.execute("""
            SELECT
                order_status,
                COUNT(*) AS total
            FROM orders
            GROUP BY order_status
        """)
        order_statuses = cursor.fetchall()
        
        # Prepare data for analytics charts

        monthly_chart_labels = [
            sale["month"] for sale in monthly_sales
        ]

        monthly_chart_values = [
            float(sale["revenue"]) for sale in monthly_sales
        ]

        daily_chart_labels = [
            sale["day"] for sale in daily_sales
        ]

        daily_chart_values = [
            float(sale["revenue"]) for sale in daily_sales
        ]

        status_chart_labels = [
            status["order_status"] for status in order_statuses
        ]

        status_chart_values = [
            int(status["total"]) for status in order_statuses
        ]


        return render_template(
            "admin_analytics.html",
            total_revenue=total_revenue,
            total_orders=total_orders,
            total_customers=total_customers,
            monthly_sales=monthly_sales,
            daily_sales=daily_sales,
            best_selling_products=best_selling_products,
            order_statuses=order_statuses,
             # Chart data
            monthly_chart_labels=monthly_chart_labels,
            monthly_chart_values=monthly_chart_values,
            daily_chart_labels=daily_chart_labels,
            daily_chart_values=daily_chart_values,
            status_chart_labels=status_chart_labels,
            status_chart_values=status_chart_values,
            product_chart_labels=product_chart_labels,
            product_chart_values=product_chart_values
        )

    except Exception as e:
        traceback.print_exc()
        return f"SALES ANALYTICS ERROR: {str(e)}", 500

    finally:
        cursor.close()
        connection.close()

@app.route("/admin/export_sales")
@admin_required
def export_sales():

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("admin_analytics"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                orders.id AS order_id,
                orders.created_at,
                users.name AS customer_name,
                users.email,
                orders.total_amount,
                orders.order_status,
                orders.coupon_code,
                orders.discount_amount
            FROM orders
            INNER JOIN users
                ON orders.user_id = users.id
            ORDER BY orders.created_at DESC
        """)

        sales = cursor.fetchall()

        import csv
        import io
        from flask import Response

        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow([
            "Order ID",
            "Order Date",
            "Customer Name",
            "Email",
            "Total Amount",
            "Order Status",
            "Coupon Code",
            "Discount Amount"
        ])

        for sale in sales:
            writer.writerow([
                sale["order_id"],
                sale["created_at"],
                sale["customer_name"],
                sale["email"],
                sale["total_amount"],
                sale["order_status"],
                sale["coupon_code"],
                sale["discount_amount"]
            ])

        response = Response(
            output.getvalue(),
            mimetype="text/csv"
        )

        response.headers["Content-Disposition"] = (
            "attachment; filename=sales_report.csv"
        )

        return response

    except Exception as e:
        traceback.print_exc()
        flash("Unable to export sales report.")
        return redirect(url_for("admin_analytics"))

    finally:
        cursor.close()
        connection.close()

# ==============================
# RUN FLASK APPLICATION
# ==============================

if __name__ == "__main__":
    app.run(debug=True)
