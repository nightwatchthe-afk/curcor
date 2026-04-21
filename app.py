import os
from datetime import UTC, datetime
from functools import wraps

from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def utcnow():
    return datetime.now(UTC)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    nickname = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Listing(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    seller_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(80), nullable=False)
    condition = db.Column(db.String(80), nullable=False)
    location = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(20), default="active", nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    seller = db.relationship("User", backref="listings")


class Conversation(db.Model):
    __table_args__ = (
        db.UniqueConstraint("listing_id", "buyer_id", name="uq_listing_buyer"),
    )

    id = db.Column(db.Integer, primary_key=True)
    listing_id = db.Column(db.Integer, db.ForeignKey("listing.id"), nullable=False)
    buyer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    listing = db.relationship("Listing", backref="conversations")
    buyer = db.relationship("User", foreign_keys=[buyer_id], backref="buying_chats")
    seller = db.relationship("User", foreign_keys=[seller_id], backref="selling_chats")


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.Integer, db.ForeignKey("conversation.id"), nullable=False
    )
    sender_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    conversation = db.relationship("Conversation", backref="messages")
    sender = db.relationship("User", backref="messages")


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    listing_id = db.Column(db.Integer, db.ForeignKey("listing.id"), nullable=False)
    buyer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(30), default="pending_payment", nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    listing = db.relationship("Listing", backref="orders")
    buyer = db.relationship("User", foreign_keys=[buyer_id], backref="purchase_orders")
    seller = db.relationship("User", foreign_keys=[seller_id], backref="sales_orders")


def create_app(test_config=None):
    app = Flask(__name__)

    db_path = os.getenv("MARKET_DB_PATH", os.path.join(app.instance_path, "market.db"))
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-secret-key"),
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )

    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    with app.app_context():
        db.create_all()

    def current_user():
        return g.user

    def login_required(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if not current_user():
                flash("请先登录后再操作。", "warning")
                return redirect(url_for("login", next=request.path))
            return view_func(*args, **kwargs)

        return wrapped

    @app.before_request
    def load_current_user():
        user_id = session.get("user_id")
        g.user = db.session.get(User, user_id) if user_id else None

    LISTING_STATUS_TEXT = {
        "active": "在售",
        "reserved": "已预订",
        "sold": "已售出",
    }
    ORDER_STATUS_TEXT = {
        "pending_payment": "待支付",
        "paid": "已支付",
        "shipped": "已发货",
        "completed": "已完成",
        "cancelled": "已取消",
    }

    @app.context_processor
    def inject_globals():
        return {
            "current_user": current_user(),
            "listing_status_text": LISTING_STATUS_TEXT,
            "order_status_text": ORDER_STATUS_TEXT,
        }

    @app.route("/")
    def index():
        listing_query = Listing.query.filter_by(status="active")

        keyword = request.args.get("q", "").strip()
        category = request.args.get("category", "").strip()
        condition = request.args.get("condition", "").strip()
        min_price = request.args.get("min_price", "").strip()
        max_price = request.args.get("max_price", "").strip()

        if keyword:
            like_keyword = f"%{keyword}%"
            listing_query = listing_query.filter(
                or_(
                    Listing.title.ilike(like_keyword),
                    Listing.description.ilike(like_keyword),
                    Listing.location.ilike(like_keyword),
                )
            )
        if category:
            listing_query = listing_query.filter(Listing.category == category)
        if condition:
            listing_query = listing_query.filter(Listing.condition == condition)
        if min_price:
            try:
                listing_query = listing_query.filter(Listing.price >= float(min_price))
            except ValueError:
                flash("最低价格格式不正确，已忽略。", "warning")
        if max_price:
            try:
                listing_query = listing_query.filter(Listing.price <= float(max_price))
            except ValueError:
                flash("最高价格格式不正确，已忽略。", "warning")

        listings = listing_query.order_by(Listing.created_at.desc()).all()
        categories = [
            item[0]
            for item in db.session.query(Listing.category)
            .filter_by(status="active")
            .distinct()
            .all()
            if item[0]
        ]
        return render_template(
            "index.html",
            listings=listings,
            categories=categories,
            selected={"q": keyword, "category": category, "condition": condition},
        )

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            nickname = request.form.get("nickname", "").strip()
            password = request.form.get("password", "").strip()

            if not username or not nickname or not password:
                flash("用户名、昵称和密码都不能为空。", "danger")
                return render_template("register.html")

            if User.query.filter_by(username=username).first():
                flash("用户名已存在，请更换。", "danger")
                return render_template("register.html")

            user = User(username=username, nickname=nickname)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()

            flash("注册成功，请登录。", "success")
            return redirect(url_for("login"))

        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "").strip()
            user = User.query.filter_by(username=username).first()

            if not user or not user.check_password(password):
                flash("用户名或密码错误。", "danger")
                return render_template("login.html")

            session["user_id"] = user.id
            flash("登录成功。", "success")
            next_path = request.args.get("next")
            return redirect(next_path or url_for("index"))

        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        session.clear()
        flash("已退出登录。", "info")
        return redirect(url_for("index"))

    @app.route("/publish", methods=["GET", "POST"])
    @login_required
    def publish_listing():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            category = request.form.get("category", "").strip() or "其他"
            condition = request.form.get("condition", "").strip() or "九成新"
            location = request.form.get("location", "").strip() or "线上"
            price_raw = request.form.get("price", "").strip()

            if not title or not description or not price_raw:
                flash("标题、描述和价格不能为空。", "danger")
                return render_template("publish.html")

            try:
                price = float(price_raw)
            except ValueError:
                flash("价格格式错误。", "danger")
                return render_template("publish.html")

            if price <= 0:
                flash("价格必须大于 0。", "danger")
                return render_template("publish.html")

            listing = Listing(
                seller_id=current_user().id,
                title=title,
                description=description,
                price=price,
                category=category,
                condition=condition,
                location=location,
                status="active",
            )
            db.session.add(listing)
            db.session.commit()
            flash("商品发布成功。", "success")
            return redirect(url_for("listing_detail", listing_id=listing.id))

        return render_template("publish.html")

    @app.route("/listing/<int:listing_id>")
    def listing_detail(listing_id: int):
        listing = db.session.get(Listing, listing_id)
        if not listing:
            flash("商品不存在。", "warning")
            return redirect(url_for("index"))

        chat = None
        if current_user() and current_user().id != listing.seller_id:
            chat = Conversation.query.filter_by(
                listing_id=listing.id, buyer_id=current_user().id
            ).first()
        return render_template("listing_detail.html", listing=listing, chat=chat)

    @app.route("/listing/<int:listing_id>/message", methods=["POST"])
    @login_required
    def send_message(listing_id: int):
        listing = db.session.get(Listing, listing_id)
        if not listing:
            flash("商品不存在。", "warning")
            return redirect(url_for("index"))
        if listing.seller_id == current_user().id:
            flash("不能给自己的商品发消息。", "warning")
            return redirect(url_for("listing_detail", listing_id=listing.id))

        content = request.form.get("content", "").strip()
        if not content:
            flash("消息内容不能为空。", "danger")
            return redirect(url_for("listing_detail", listing_id=listing.id))

        chat = Conversation.query.filter_by(
            listing_id=listing.id, buyer_id=current_user().id
        ).first()
        if not chat:
            chat = Conversation(
                listing_id=listing.id,
                buyer_id=current_user().id,
                seller_id=listing.seller_id,
            )
            db.session.add(chat)
            db.session.flush()

        message = Message(conversation_id=chat.id, sender_id=current_user().id, content=content)
        db.session.add(message)
        db.session.commit()
        flash("消息已发送。", "success")
        return redirect(url_for("conversation_detail", conversation_id=chat.id))

    @app.route("/conversations")
    @login_required
    def conversations():
        chats = (
            Conversation.query.filter(
                or_(
                    Conversation.buyer_id == current_user().id,
                    Conversation.seller_id == current_user().id,
                )
            )
            .order_by(Conversation.created_at.desc())
            .all()
        )
        latest_message_map = {}
        for chat in chats:
            latest_message = (
                Message.query.filter_by(conversation_id=chat.id)
                .order_by(Message.created_at.desc())
                .first()
            )
            latest_message_map[chat.id] = latest_message
        return render_template(
            "conversations.html", conversations=chats, latest_message_map=latest_message_map
        )

    @app.route("/conversations/<int:conversation_id>", methods=["GET", "POST"])
    @login_required
    def conversation_detail(conversation_id: int):
        chat = db.session.get(Conversation, conversation_id)
        if not chat:
            flash("会话不存在。", "warning")
            return redirect(url_for("conversations"))

        if current_user().id not in (chat.buyer_id, chat.seller_id):
            flash("无权查看此会话。", "danger")
            return redirect(url_for("conversations"))

        if request.method == "POST":
            content = request.form.get("content", "").strip()
            if content:
                message = Message(
                    conversation_id=chat.id, sender_id=current_user().id, content=content
                )
                db.session.add(message)
                db.session.commit()
                flash("消息已发送。", "success")
            else:
                flash("消息不能为空。", "warning")

            return redirect(url_for("conversation_detail", conversation_id=chat.id))

        messages = (
            Message.query.filter_by(conversation_id=chat.id)
            .order_by(Message.created_at.asc())
            .all()
        )
        return render_template("conversation_detail.html", chat=chat, messages=messages)

    @app.route("/listing/<int:listing_id>/buy", methods=["POST"])
    @login_required
    def buy_listing(listing_id: int):
        listing = db.session.get(Listing, listing_id)
        if not listing:
            flash("商品不存在。", "warning")
            return redirect(url_for("index"))
        if listing.seller_id == current_user().id:
            flash("不能购买自己的商品。", "warning")
            return redirect(url_for("listing_detail", listing_id=listing.id))
        if listing.status != "active":
            flash("该商品当前不可购买。", "danger")
            return redirect(url_for("listing_detail", listing_id=listing.id))

        existing_order = Order.query.filter(
            Order.listing_id == listing.id, Order.status != "cancelled"
        ).first()
        if existing_order:
            flash("该商品已被其他用户下单。", "warning")
            return redirect(url_for("listing_detail", listing_id=listing.id))

        order = Order(
            listing_id=listing.id,
            buyer_id=current_user().id,
            seller_id=listing.seller_id,
            total_price=listing.price,
            status="pending_payment",
        )
        listing.status = "reserved"
        db.session.add(order)
        db.session.commit()
        flash("下单成功，等待支付。", "success")
        return redirect(url_for("orders"))

    @app.route("/orders")
    @login_required
    def orders():
        buy_orders = (
            Order.query.filter_by(buyer_id=current_user().id)
            .order_by(Order.created_at.desc())
            .all()
        )
        sell_orders = (
            Order.query.filter_by(seller_id=current_user().id)
            .order_by(Order.created_at.desc())
            .all()
        )
        return render_template("orders.html", buy_orders=buy_orders, sell_orders=sell_orders)

    @app.route("/orders/<int:order_id>/pay", methods=["POST"])
    @login_required
    def pay_order(order_id: int):
        order = db.session.get(Order, order_id)
        if not order:
            flash("订单不存在。", "warning")
            return redirect(url_for("orders"))

        if order.buyer_id != current_user().id:
            flash("只有买家可以支付该订单。", "danger")
            return redirect(url_for("orders"))

        if order.status != "pending_payment":
            flash("当前订单状态不能支付。", "warning")
            return redirect(url_for("orders"))

        order.status = "paid"
        db.session.commit()
        flash("支付成功，等待卖家发货。", "success")
        return redirect(url_for("orders"))

    @app.route("/orders/<int:order_id>/status", methods=["POST"])
    @login_required
    def update_order_status(order_id: int):
        order = db.session.get(Order, order_id)
        if not order:
            flash("订单不存在。", "warning")
            return redirect(url_for("orders"))
        if order.seller_id != current_user().id:
            flash("只有卖家可以更新订单状态。", "danger")
            return redirect(url_for("orders"))

        new_status = request.form.get("status", "").strip()
        transitions = {
            "pending_payment": {"paid", "cancelled"},
            "paid": {"shipped", "cancelled"},
            "shipped": {"completed"},
            "completed": set(),
            "cancelled": set(),
        }

        if new_status not in transitions.get(order.status, set()):
            flash("非法的状态流转。", "danger")
            return redirect(url_for("orders"))

        order.status = new_status
        if new_status == "completed":
            order.listing.status = "sold"
        elif new_status == "cancelled":
            order.listing.status = "active"
        db.session.commit()
        flash("订单状态更新成功。", "success")
        return redirect(url_for("orders"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        my_listings = (
            Listing.query.filter_by(seller_id=current_user().id)
            .order_by(Listing.created_at.desc())
            .all()
        )
        return render_template("dashboard.html", my_listings=my_listings)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
