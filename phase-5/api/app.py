import json
import os

import boto3
import psycopg
from flask import Flask, jsonify, request

app = Flask(__name__)

REGION = os.environ.get("AWS_REGION", "eu-north-1")
DB_HOST = os.environ["DB_HOST"]
DB_NAME = os.environ.get("DB_NAME", "foodzone")
DB_SECRET_ARN = os.environ["DB_SECRET_ARN"]


def get_db_credentials():
    client = boto3.client("secretsmanager", region_name=REGION)
    response = client.get_secret_value(SecretId=DB_SECRET_ARN)
    return json.loads(response["SecretString"])


def get_connection():
    creds = get_db_credentials()
    return psycopg.connect(
        host=DB_HOST,
        dbname=DB_NAME,
        user=creds["username"],
        password=creds["password"],
        sslmode="require",
        connect_timeout=5,
    )


@app.get("/api/health")
def health():
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
        return jsonify(status="ok", database="reachable")
    except Exception as error:
        return jsonify(status="error", database=str(error)), 500


@app.get("/api/orders")
def list_orders():
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, customer_name, item, quantity, created_at "
            "FROM orders ORDER BY id DESC LIMIT 50"
        ).fetchall()
    orders = [
        {"id": r[0], "customer_name": r[1], "item": r[2],
         "quantity": r[3], "created_at": r[4].isoformat()}
        for r in rows
    ]
    return jsonify(orders)


@app.post("/api/orders")
def create_order():
    data = request.get_json(silent=True) or {}
    customer_name = str(data.get("customer_name", "")).strip()
    item = str(data.get("item", "")).strip()
    quantity = data.get("quantity", 1)

    if not customer_name or not item:
        return jsonify(error="customer_name and item are required"), 400
    if type(quantity) is not int or quantity < 1:
        return jsonify(error="quantity must be a positive whole number"), 400

    with get_connection() as conn:
        new_id = conn.execute(
            "INSERT INTO orders (customer_name, item, quantity) "
            "VALUES (%s, %s, %s) RETURNING id",
            (customer_name, item, quantity),
        ).fetchone()[0]
    return jsonify(id=new_id, customer_name=customer_name, item=item, quantity=quantity), 201