from app import Conversation, Listing, Message, Order, User, create_app, db


def register(client, username, nickname, password):
    return client.post(
        "/register",
        data={"username": username, "nickname": nickname, "password": password},
        follow_redirects=True,
    )


def login(client, username, password):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def logout(client):
    return client.post("/logout", follow_redirects=True)


def test_register_login_and_publish(tmp_path):
    db_file = tmp_path / "test.db"
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}",
        }
    )
    client = app.test_client()

    response = register(client, "alice", "爱丽丝", "password123")
    assert "注册成功".encode("utf-8") in response.data

    response = login(client, "alice", "password123")
    assert "登录成功".encode("utf-8") in response.data

    response = client.post(
        "/publish",
        data={
            "title": "二手键盘",
            "description": "九成新机械键盘，手感很好",
            "price": "199",
            "category": "数码",
            "condition": "九成新",
            "location": "上海",
        },
        follow_redirects=True,
    )
    assert "商品发布成功".encode("utf-8") in response.data
    assert "二手键盘".encode("utf-8") in response.data

    with app.app_context():
        listing = Listing.query.filter_by(title="二手键盘").first()
        assert listing is not None
        assert listing.status == "active"


def test_message_and_order_flow(tmp_path):
    db_file = tmp_path / "test_flow.db"
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}",
        }
    )
    client = app.test_client()

    register(client, "seller", "卖家", "pass123")
    login(client, "seller", "pass123")
    client.post(
        "/publish",
        data={
            "title": "iPad mini",
            "description": "128G，自用",
            "price": "1899",
            "category": "数码",
            "condition": "八成新",
            "location": "北京",
        },
        follow_redirects=True,
    )
    logout(client)

    register(client, "buyer", "买家", "pass123")
    login(client, "buyer", "pass123")

    with app.app_context():
        listing = Listing.query.filter_by(title="iPad mini").first()
        assert listing is not None
        listing_id = listing.id

    response = client.post(
        f"/listing/{listing_id}/message",
        data={"content": "这个最低多少？"},
        follow_redirects=True,
    )
    assert "消息已发送".encode("utf-8") in response.data

    response = client.post(f"/listing/{listing_id}/buy", follow_redirects=True)
    assert "下单成功".encode("utf-8") in response.data

    with app.app_context():
        order = Order.query.filter_by(listing_id=listing_id).first()
        assert order is not None
        assert order.status == "pending_payment"
        order_id = order.id

    response = client.post(f"/orders/{order_id}/pay", follow_redirects=True)
    assert "支付成功".encode("utf-8") in response.data

    logout(client)
    login(client, "seller", "pass123")

    response = client.post(
        f"/orders/{order_id}/status", data={"status": "shipped"}, follow_redirects=True
    )
    assert "订单状态更新成功".encode("utf-8") in response.data

    response = client.post(
        f"/orders/{order_id}/status", data={"status": "completed"}, follow_redirects=True
    )
    assert "订单状态更新成功".encode("utf-8") in response.data

    with app.app_context():
        order = db.session.get(Order, order_id)
        listing = db.session.get(Listing, listing_id)
        chat = Conversation.query.filter_by(listing_id=listing_id).first()
        assert order.status == "completed"
        assert listing.status == "sold"
        assert chat is not None
        assert Message.query.filter_by(conversation_id=chat.id).count() == 1
