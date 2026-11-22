"""Payments: provider interface and registry, payments, provider events (webhooks), refunds.

The Core ships two providers: bank transfer (confirmed by staff) and a test simulator.
Real payment providers are adapters registered by modules, see providers/base.py.
"""
