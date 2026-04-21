# 闲鱼风格二手交易平台（MVP）

这是一个基于 Flask + SQLite 的可运行二手交易平台示例，包含从发布商品到聊天咨询、下单支付、卖家发货、订单完成的核心流程。

## 功能概览

- 用户注册、登录、退出
- 商品发布与个人商品管理
- 首页商品浏览与筛选（关键词、分类、成色、价格）
- 商品详情页
- 买卖家私信会话
- 下单流程与订单状态流转
  - 买家：下单、支付
  - 卖家：发货、完成订单、取消订单

## 技术栈

- Flask
- Flask-SQLAlchemy
- SQLite
- Jinja2 模板
- Pytest（基础流程测试）

## 快速启动

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

启动后访问：`http://127.0.0.1:5000`

## 运行测试

```bash
pytest -q
```

## 项目结构

```text
.
├── app.py
├── requirements.txt
├── static/
│   └── style.css
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── register.html
│   ├── login.html
│   ├── publish.html
│   ├── listing_detail.html
│   ├── conversations.html
│   ├── conversation_detail.html
│   ├── orders.html
│   └── dashboard.html
└── tests/
    └── test_app.py
```