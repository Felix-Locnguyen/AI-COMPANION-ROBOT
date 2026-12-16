"""WP-05 — jobs/outbox bền (port pattern từ Mika core/run/Outbox.kt).

Trạng thái: pending → claimed → running → succeeded
                            ├→ failed (retry ≤ max_attempts) → pending … → dead
                            └→ uncertain (đã gửi ra ngoài, chưa xác nhận — WP-07)
"""
