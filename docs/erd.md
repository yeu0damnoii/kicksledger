# Entity Relationship Diagram

```mermaid
erDiagram
    brands ||--o{ models : has
    models ||--o{ pairs : "stocked as"
    pairs ||--o| sales : "sold in"
    channels ||--o{ sales : "sold via"
    brands {
        int brand_id PK
        text name UK
    }
    models {
        int model_id PK
        int brand_id FK
        text name
        text colorway
        text sku UK
    }
    pairs {
        int pair_id PK
        int model_id FK
        numeric size
        text condition
        numeric purchase_price "CHECK >= 0"
        date purchased_at
        text source
        text status "in_stock|listed|sold|returned"
    }
    channels {
        int channel_id PK
        text name UK
    }
    sales {
        int sale_id PK
        int pair_id FK,UK
        int channel_id FK
        numeric sale_price
        numeric fee
        numeric shipping
        date sold_at
    }
    ai_query_log {
        int log_id PK
        timestamptz asked_at
        text question
        text generated_sql
        boolean blocked
        text error
        int row_count
        int duration_ms
    }
```
