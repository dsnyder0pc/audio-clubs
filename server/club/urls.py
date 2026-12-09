from django.urls import path

from . import auth_views as a
from . import member_views as m
from . import sc_views as s

urlpatterns = [
    path("me", a.me),
    path("auth/email", a.email_request),
    path("auth/code", a.code_signin),
    path("auth/link/<str:token>", a.link_peek),
    path("auth/link/<str:token>/confirm", a.link_confirm),
    path("auth/signout", a.sign_out),
    path("passkey/register/options", a.passkey_register_options),
    path("passkey/register/verify", a.passkey_register_verify),
    path("passkey/login/options", a.passkey_login_options),
    path("passkey/login/verify", a.passkey_login_verify),
    path("passkey/<int:pk>/delete", a.passkey_delete),

    path("join", m.join),
    path("renew", m.renew),
    path("pay/return", m.pay_return),
    path("pay/capture", m.pay_capture),
    path("pay/cancel", m.pay_cancel),
    path("pay/pretend/<str:checkout_id>", m.pay_pretend),
    path("profile", m.profile_save),
    path("interest-counts", m.interest_counts),
    path("nearby", m.nearby),
    path("finder", m.finder),

    path("sc/me", s.sc_me),
    path("sc/checkin", s.checkin),
    path("sc/checkin-me", s.checkin_me),
    path("sc/search", s.search),
    path("sc/checkins", s.checkins),
    path("sc/guest", s.guest),
    path("sc/payment", s.payment),
    path("sc/payments", s.payments),
    path("sc/candidates", s.candidates),
    path("sc/call", s.log_call),
    path("sc/approve", s.approve),
    path("sc/people", s.people),
    path("sc/person/<int:pk>", s.person),
    path("sc/person/<int:pk>/edit", s.person_edit),
    path("sc/send-link", s.send_link),
    path("sc/roles", s.roles),
    path("sc/role/grant", s.role_grant),
    path("sc/role/end", s.role_end),
    path("sc/audit", s.audit_log),
    path("sc/poc/outbox", s.outbox),
    path("sc/poc/a6", s.set_a6),
    path("sc/poc/pretend-pay", s.set_pretend_pay),
    path("sc/poc/cards", s.sample_cards),
]
