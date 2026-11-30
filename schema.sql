-- =============================================================================
-- BANCO DIGITAL - SCHEMA ENXUTO (PostgreSQL / Supabase)
-- =============================================================================
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Contas
CREATE TABLE IF NOT EXISTS public.accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE RESTRICT,
    account_number VARCHAR(20) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    document_cpf VARCHAR(11) NOT NULL UNIQUE,
    balance NUMERIC(15, 2) NOT NULL DEFAULT 0.00 CHECK (balance >= 0.00),
    daily_limit NUMERIC(15, 2) NOT NULL DEFAULT 10000.00,
    pin_hash TEXT NOT NULL,
    failed_pin_attempts INT NOT NULL DEFAULT 0,
    pin_locked_until TIMESTAMPTZ NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Transações (Ledger)
CREATE TABLE IF NOT EXISTS public.transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key VARCHAR(64) NOT NULL UNIQUE,
    sender_account_id UUID NULL REFERENCES public.accounts(id),
    receiver_account_id UUID NULL REFERENCES public.accounts(id),
    amount NUMERIC(15, 2) NOT NULL CHECK (amount > 0.00),
    transaction_type VARCHAR(30) NOT NULL,
    description VARCHAR(255) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Produtos e Investimentos
CREATE TABLE IF NOT EXISTS public.financial_products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    annual_yield_rate NUMERIC(6, 4) NOT NULL,
    min_investment NUMERIC(15, 2) NOT NULL DEFAULT 10.00,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS public.account_investments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL REFERENCES public.accounts(id),
    product_code VARCHAR(30) NOT NULL,
    principal_amount NUMERIC(15, 2) NOT NULL CHECK (principal_amount > 0.00),
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Empréstimos (Tabela Price)
CREATE TABLE IF NOT EXISTS public.loans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL REFERENCES public.accounts(id),
    principal_amount NUMERIC(15, 2) NOT NULL,
    installments_count INT NOT NULL,
    installment_amount NUMERIC(15, 2) NOT NULL,
    total_payable NUMERIC(15, 2) NOT NULL,
    outstanding_balance NUMERIC(15, 2) NOT NULL,
    paid_installments INT NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Auditoria AppSec
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NULL,
    account_id UUID NULL,
    event_type VARCHAR(50) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Row Level Security (RLS)
ALTER TABLE public.accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.financial_products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.account_investments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.loans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

CREATE POLICY own_account ON public.accounts FOR SELECT TO authenticated USING (auth.uid() = user_id);

-- RPC 1: Transferência PIX Atômica com Lock Pessimista (FOR UPDATE)
CREATE OR REPLACE FUNCTION public.execute_atomic_transfer(
    p_sender_id UUID,
    p_receiver_id UUID,
    p_amount NUMERIC(15, 2),
    p_idempotency_key VARCHAR(64),
    p_description VARCHAR(255) DEFAULT 'Transferência PIX'
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    v_tx public.transactions%ROWTYPE;
    v_sender public.accounts%ROWTYPE;
    v_receiver public.accounts%ROWTYPE;
    v_tx_id UUID;
BEGIN
    IF p_sender_id = p_receiver_id THEN
        RAISE EXCEPTION 'SELF_TRANSFER_NOT_ALLOWED';
    END IF;

    -- Verifica Idempotência
    SELECT * INTO v_tx FROM public.transactions WHERE idempotency_key = p_idempotency_key;
    IF FOUND THEN
        SELECT * INTO v_sender FROM public.accounts WHERE id = p_sender_id;
        RETURN jsonb_build_object(
            'transaction_id', v_tx.id,
            'amount', v_tx.amount,
            'new_balance', v_sender.balance,
            'idempotent_replay', TRUE
        );
    END IF;

    -- Lock ordenado por UUID para evitar Deadlock
    IF p_sender_id < p_receiver_id THEN
        SELECT * INTO v_sender FROM public.accounts WHERE id = p_sender_id FOR UPDATE;
        SELECT * INTO v_receiver FROM public.accounts WHERE id = p_receiver_id FOR UPDATE;
    ELSE
        SELECT * INTO v_receiver FROM public.accounts WHERE id = p_receiver_id FOR UPDATE;
        SELECT * INTO v_sender FROM public.accounts WHERE id = p_sender_id FOR UPDATE;
    END IF;

    IF v_sender.balance < p_amount THEN
        RAISE EXCEPTION 'INSUFFICIENT_FUNDS';
    END IF;

    UPDATE public.accounts SET balance = balance - p_amount WHERE id = p_sender_id;
    UPDATE public.accounts SET balance = balance + p_amount WHERE id = p_receiver_id;

    INSERT INTO public.transactions (idempotency_key, sender_account_id, receiver_account_id, amount, transaction_type, description)
    VALUES (p_idempotency_key, p_sender_id, p_receiver_id, p_amount, 'TRANSFER', p_description)
    RETURNING id INTO v_tx_id;

    RETURN jsonb_build_object(
        'transaction_id', v_tx_id,
        'amount', p_amount,
        'new_balance', v_sender.balance - p_amount,
        'idempotent_replay', FALSE
    );
END;
$$;

-- RPC 2: Depósito / Débito / Crédito Atômico com Idempotência
CREATE OR REPLACE FUNCTION public.execute_atomic_balance_change(
    p_account_id UUID,
    p_delta NUMERIC(15, 2),
    p_tx_type VARCHAR(30),
    p_idempotency_key VARCHAR(64),
    p_description VARCHAR(255)
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    v_tx public.transactions%ROWTYPE;
    v_acc public.accounts%ROWTYPE;
    v_new_balance NUMERIC(15, 2);
    v_tx_id UUID;
BEGIN
    SELECT * INTO v_tx FROM public.transactions WHERE idempotency_key = p_idempotency_key;
    IF FOUND THEN
        SELECT * INTO v_acc FROM public.accounts WHERE id = p_account_id;
        RETURN jsonb_build_object(
            'transaction_id', v_tx.id,
            'amount', v_tx.amount,
            'new_balance', v_acc.balance,
            'idempotent_replay', TRUE
        );
    END IF;

    SELECT * INTO v_acc FROM public.accounts WHERE id = p_account_id FOR UPDATE;
    v_new_balance := v_acc.balance + p_delta;

    IF v_new_balance < 0.00 THEN
        RAISE EXCEPTION 'INSUFFICIENT_FUNDS';
    END IF;

    UPDATE public.accounts SET balance = v_new_balance WHERE id = p_account_id;

    INSERT INTO public.transactions (
        idempotency_key, sender_account_id, receiver_account_id, amount, transaction_type, description
    ) VALUES (
        p_idempotency_key,
        CASE WHEN p_delta < 0 THEN p_account_id ELSE NULL END,
        CASE WHEN p_delta > 0 THEN p_account_id ELSE NULL END,
        ABS(p_delta),
        p_tx_type,
        p_description
    ) RETURNING id INTO v_tx_id;

    RETURN jsonb_build_object(
        'transaction_id', v_tx_id,
        'amount', ABS(p_delta),
        'new_balance', v_new_balance,
        'idempotent_replay', FALSE
    );
END;
$$;

INSERT INTO public.financial_products (code, name, annual_yield_rate, min_investment) VALUES
    ('CDB_100_CDI', 'CDB Liquidez Diária 100% CDI', 0.1125, 10.00),
    ('CAIXINHA', 'Caixinha Reserva Imediata', 0.1075, 1.00),
    ('LCI_ISENTA', 'LCI Imobiliário (Isento de IR)', 0.1050, 100.00)
ON CONFLICT (code) DO NOTHING;
