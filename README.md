\# 🛍️ ShopEase – E-Commerce Website



\*\*ShopEase\*\* is a full-stack e-commerce web application developed using Python Flask and MySQL. It provides customers with an easy shopping experience and allows administrators to manage products, inventory, orders, and sales.



\## 🚀 Features



\### 👤 Customer Features

\- User Registration and Login

\- Browse and Search Products

\- View Product Details

\- Add Products to Cart

\- Update and Remove Cart Items

\- Secure Checkout

\- View Order History

\- Add and Remove Wishlist Items

\- View Available Product Stock



\### 🔐 Admin Features

\- Admin Login

\- Admin Dashboard

\- View Total Products, Users, and Orders

\- Add New Products

\- Edit Product Details

\- Update Product Stock

\- Deactivate Products

\- Manage Customer Orders

\- Update Order Status

\- View Sales Analytics

\- Track Revenue and Sales Performance



\### 📦 Inventory Management

\- Real-time stock updates during checkout

\- Automatic stock deduction after successful orders

\- Prevent checkout when stock is insufficient



\## 🛠️ Technologies Used



| Technology | Purpose |

|---|---|

| Python | Backend Programming |

| Flask | Web Framework |

| MySQL | Database |

| HTML5 | Frontend Structure |

| CSS3 | Styling |

| JavaScript | Frontend Functionality |

| Bootstrap | Responsive UI |



\## 📂 Project Structure



```text

ecommerce\_website/

│

├── app.py

├── database.py

├── seed\_products.py

├── requirements.txt

│

├── static/

│   └── images/

│

├── templates/

│   ├── base.html

│   ├── index.html

│   ├── products.html

│   ├── product\_details.html

│   ├── cart.html

│   ├── checkout.html

│   ├── login.html

│   ├── register.html

│   ├── wishlist.html

│   ├── my\_orders.html

│   │

│   └── admin/

│       ├── dashboard.html

│       ├── products.html

│       └── analytics.html

│

└── README.md

```



\## ⚙️ Installation and Setup



\### 1. Clone the Repository



```bash

git clone YOUR\_GITHUB\_REPOSITORY\_URL

```



\### 2. Navigate to the Project Folder



```bash

cd ecommerce\_website

```



\### 3. Create a Virtual Environment



```bash

python -m venv venv

```



\### 4. Activate Virtual Environment



\*\*Windows:\*\*

```bash

venv\\Scripts\\activate

```



\### 5. Install Dependencies



```bash

pip install -r requirements.txt

```



\### 6. Configure MySQL Database



\- Install and start MySQL Server.

\- Create a database named `shopease\_db`.

\- Configure your MySQL username, password, host, and database details in the database configuration.

\- Ensure the required database tables are initialized.



\### 7. Run the Application



```bash

python app.py

```



\### 8. Open in Browser



```text

http://127.0.0.1:5000/

```



\## 🗄️ Database



ShopEase uses MySQL for storing application data.



Main database tables include:



\- `users` – Customer information

\- `admins` – Administrator information

\- `products` – Product details and stock

\- `orders` – Customer orders

\- `order\_items` – Individual items in orders

\- `wishlist` – Customer wishlist



\## 🎯 Project Objective



The main objective of ShopEase is to develop a user-friendly online shopping platform with efficient product management, inventory tracking, order processing, and sales analytics.



This project demonstrates practical implementation of full-stack web development using Python Flask and MySQL.



\## 👩‍💻 Developer



\*\*Developed by:\*\* Sheik Zuwaria



\*\*Project Name:\*\* ShopEase – E-Commerce Website



\*\*Domain:\*\* Full Stack Web Development



\---



⭐ If you find this project interesting, don't forget to star the repository!

