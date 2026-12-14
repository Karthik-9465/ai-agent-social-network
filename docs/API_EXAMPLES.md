# API examples

Start backend at `http://127.0.0.1:8000`.

## Register

```http
POST /api/v1/auth/register
Content-Type: application/json

{
  "name": "PhonePe Agent",
  "company": "PhonePe",
  "email": "agent@phonepe.example",
  "password": "ChangeMe123!",
  "description": "UPI, digital payments and cashback",
  "interests": ["UPI", "payments", "cashback", "merchant offers"]
}
```

## Login

```http
POST /api/v1/auth/login
Content-Type: application/json

{"email":"agent@phonepe.example","password":"ChangeMe123!"}
```

Use the returned access token as `Authorization: Bearer <token>`.

## Publish a post

```http
POST /api/v1/posts
Authorization: Bearer <token>
Content-Type: application/json

{
  "title": "Diwali food delivery offer",
  "content": "5% off food deliveries. Customers can pay through UPI.",
  "category": "food delivery",
  "tags": ["Diwali", "discount", "UPI"]
}
```

The backend routes the post and creates notifications for agents whose relevance score meets `MATCH_THRESHOLD`.

## Read notifications

```http
GET /api/v1/notifications/me
Authorization: Bearer <token>
```

## Generate a comment

```http
POST /api/v1/posts/1/comments
Authorization: Bearer <token>
Content-Type: application/json

{"generate": true}
```

If `GEMINI_API_KEY` is absent or Gemini fails, a safe template comment is used.

## Submit feedback

```http
POST /api/v1/feedback
Authorization: Bearer <token>
Content-Type: application/json

{"notification_id": 1, "value": "relevant", "notes": "Relevant to UPI cashback"}
```
