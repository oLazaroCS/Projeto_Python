-- =============================================================================
-- BANCO DIGITAL - SCHEMA FINANCEIRO SEGURO (PostgreSQL / Supabase)
-- Padrão: NUMERIC(15,2) para valores monetários, RLS habilitado, RPCs atômicas
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. TABELA DE CONTAS BANCÁRIAS (accounts)
CREATE TABLE IF NOT EXISTS public.accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE RESTRICT,
    account_number VARCHAR(20) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    document_cpf VARCHAR(11) NOT NULL UNIQUE,
    balance NUMERIC(15, 2) NOT NULL DEFAULT 0.00 CHECK (balance >= 0.00),
    daily_transfer_limit NUMERIC(15, 2) NOT NULL DEFAULT 10000.00 CHECK (daily_transfer_limit >= 0.00),
    pin_hash TEXT NULL,
    failed_pin_attempts INT NOT NULL DEFAULT 0 CHECK (failed_pin_attempts >= 0),
    pin_locked_until TIMESTAMPTZ NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'BLOCKED', 'CLOSED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. TABELA DE TRANSAÇÕES / LEDGER (transactions)
CREATE TABLE IF NOT EXISTS public.transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key VARCHAR(64) NOT NULL UNIQUE,
    sender_account_id UUID NULL REFERENCES public.accounts(id) ON DELETE RESTRICT,
    receiver_account_id UUID NULL REFERENCES public.accounts(id) ON DELETE RESTRICT,
    amount NUMERIC(15, 2) NOT NULL CHECK (amount > 0.00),
    transaction_type VARCHAR(30) NOT NULL CHECK (
        transaction_type IN ('DEPOSIT', 'TRANSFER', 'INVESTMENT_APPLY', 'INVESTMENT_REDEEM', 'LOAN_DISBURSEMENT', 'LOAN_PAYMENT')
    ),
    description VARCHAR(255) NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'COMPLETED' CHECK (status IN ('PENDING', 'COMPLETED', 'FAILED', 'REVERSED')),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_transactions_sender_created ON public.transactions (sender_account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_receiver_created ON public.transactions (receiver_account_id, created_at DESC);

-- 3. CATÁLOGO DE PRODUTOS FINANCEIROS (financial_products)
CREATE TABLE IF NOT EXISTS public.financial_products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    category VARCHAR(30) NOT NULL CHECK (category IN ('FIXED_INCOME', 'SAVINGS_BOX', 'CASHBACK_CARD')),
    annual_yield_rate NUMERIC(6, 4) NOT NULL CHECK (annual_yield_rate >= 0),
    min_investment NUMERIC(15, 2) NOT NULL DEFAULT 10.00 CHECK (min_investment > 0.00),
    liquidity VARCHAR(20) NOT NULL DEFAULT 'DAILY' CHECK (liquidity IN ('DAILY', 'MATURITY_30D', 'MATURITY_90D', 'MATURITY_365D')),
    risk_level VARCHAR(15) NOT NULL DEFAULT 'LOW' CHECK (risk_level IN ('LOW', 'MEDIUM', 'HIGH')),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. POSIÇÕES DE INVESTIMENTO DO CLIENTE (account_investments)
CREATE TABLE IF NOT EXISTS public.account_investments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL REFERENCES public.accounts(id) ON DELETE RESTRICT,
    product_id UUID NOT NULL REFERENCES public.financial_products(id) ON DELETE RESTRICT,
    principal_amount NUMERIC(15, 2) NOT NULL CHECK (principal_amount > 0.00),
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'REDEEMED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    redeemed_at TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS idx_investments_account ON public.account_investments (account_id, status);

-- 5. EMPRÉSTIMOS / CRÉDITO (loans)
CREATE TABLE IF NOT EXISTS public.loans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL REFERENCES public.accounts(id) ON DELETE RESTRICT,
    principal_amount NUMERIC(15, 2) NOT NULL CHECK (principal_amount > 0.00),
    monthly_interest_rate NUMERIC(6, 4) NOT NULL CHECK (monthly_interest_rate > 0),
    installments_count INT NOT NULL CHECK (installments_count BETWEEN 1 AND 72),
    installment_amount NUMERIC(15, 2) NOT NULL CHECK (installment_amount > 0.00),
    total_payable NUMERIC(15, 2) NOT NULL CHECK (total_payable >= principal_amount),
    outstanding_balance NUMERIC(15, 2) NOT NULL CHECK (outstanding_balance >= 0.00),
    paid_installments INT NOT NULL DEFAULT 0 CHECK (paid_installments >= 0),
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'PAID_OFF', 'DEFAULTED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_loans_account ON public.loans (account_id, status);

-- 6. TRILHA DE AUDITORIA IMUTÁVEL (audit_logs)
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NULL,
    account_id UUID NULL,
    event_type VARCHAR(50) NOT NULL,
    severity VARCHAR(15) NOT NULL DEFAULT 'INFO' CHECK (severity IN ('INFO', 'WARNING', 'CRITICAL')),
    ip_address VARCHAR(45) NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_account_created ON public.audit_logs (account_id, created_at DESC);

-- =============================================================================
-- ROW LEVEL SECURITY (RLS) - DEFESA EM PROFUNDIDADE
-- Nenhuma escrita direta via cliente anon/authenticated; apenas leitura do próprio dono.
-- Operações transacionais ocorrem via backend (service_role) e RPCs SECURITY DEFINER.
-- =============================================================================

ALTER TABLE public.accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.financial_products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.account_investments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.loans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

CREATE POLICY accounts_select_own ON public.accounts
    FOR SELECT TO authenticated
    USING (auth.uid() = user_id);

CREATE POLICY transactions_select_own ON public.transactions
    FOR SELECT TO authenticated
    USING (
        sender_account_id IN (SELECT id FROM public.accounts WHERE user_id = auth.uid())
        OR receiver_account_id IN (SELECT id FROM public.accounts WHERE user_id = auth.uid())
    );

CREATE POLICY products_select_all ON public.financial_products
    FOR SELECT TO authenticated
    USING (active = TRUE);

CREATE POLICY investments_select_own ON public.account_investments
    FOR SELECT TO authenticated
    USING (account_id IN (SELECT id FROM public.accounts WHERE user_id = auth.uid()));

CREATE POLICY loans_select_own ON public.loans
    FOR SELECT TO authenticated
    USING (account_id IN (SELECT id FROM public.accounts WHERE user_id = auth.uid()));

-- =============================================================================
-- FUNÇÃO RPC 1: TRANSFERÊNCIA ATÔMICA COM LOCK PESSIMISTA E PREVENÇÃO DE DEADLOCK
-- =============================================================================
CREATE OR REPLACE FUNCTION public.execute_atomic_transfer(
    p_sender_account_id UUID,
    p_receiver_account_id UUID,
    p_amount NUMERIC(15, 2),
    p_idempotency_key VARCHAR(64),
    p_description VARCHAR(255) DEFAULT 'Transferência PIX/TED'
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_existing_tx public.transactions%ROWTYPE;
    v_sender public.accounts%ROWTYPE;
    v_receiver public.accounts%ROWTYPE;
    v_new_tx_id UUID;
    v_new_sender_balance NUMERIC(15, 2);
BEGIN
    -- 1. Validações básicas
    IF p_amount IS NULL OR p_amount <= 0.00 THEN
        RAISE EXCEPTION 'INVALID_AMOUNT: O valor da transferência deve ser maior que zero.';
    END IF;

    IF p_sender_account_id = p_receiver_account_id THEN
        RAISE EXCEPTION 'SELF_TRANSFER_NOT_ALLOWED: Conta de origem e destino não podem ser iguais.';
    END IF;

    -- 2. Verificação de Idempotência
    SELECT * INTO v_existing_tx
    FROM public.transactions
    WHERE idempotency_key = p_idempotency_key;

    IF FOUND THEN
        SELECT balance INTO v_new_sender_balance FROM public.accounts WHERE id = p_sender_account_id;
        RETURN jsonb_build_object(
            'transaction_id', v_existing_tx.id,
            'idempotency_key', v_existing_tx.idempotency_key,
            'sender_account_id', v_existing_tx.sender_account_id,
            'receiver_account_id', v_existing_tx.receiver_account_id,
            'amount', v_existing_tx.amount,
            'sender_new_balance', v_new_sender_balance,
            'status', v_existing_tx.status,
            'idempotent_replay', TRUE,
            'created_at', v_existing_tx.created_at
        );
    END IF;

    -- 3. Lock pessimista ordenado por UUID para evitar Deadlock em transferências cruzadas (A->B e B->A)
    IF p_sender_account_id < p_receiver_account_id THEN
        SELECT * INTO v_sender FROM public.accounts WHERE id = p_sender_account_id FOR UPDATE;
        SELECT * INTO v_receiver FROM public.accounts WHERE id = p_receiver_account_id FOR UPDATE;
    ELSE
        SELECT * INTO v_receiver FROM public.accounts WHERE id = p_receiver_account_id FOR UPDATE;
        SELECT * INTO v_sender FROM public.accounts WHERE id = p_sender_account_id FOR UPDATE;
    END IF;

    IF v_sender.id IS NULL THEN
        RAISE EXCEPTION 'SENDER_NOT_FOUND: Conta de origem não encontrada.';
    END IF;

    IF v_receiver.id IS NULL THEN
        RAISE EXCEPTION 'RECEIVER_NOT_FOUND: Conta de destino não encontrada.';
    END IF;

    IF v_sender.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'SENDER_ACCOUNT_INACTIVE: Conta de origem não está ativa.';
    END IF;

    IF v_receiver.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'RECEIVER_ACCOUNT_INACTIVE: Conta de destino não está ativa.';
    END IF;

    -- 4. Verificação de saldo sob lock
    IF v_sender.balance < p_amount THEN
        RAISE EXCEPTION 'INSUFFICIENT_FUNDS: Saldo insuficiente para realizar a transferência.';
    END IF;

    -- 5. Débito e Crédito atômicos
    v_new_sender_balance := v_sender.balance - p_amount;

    UPDATE public.accounts
    SET balance = v_new_sender_balance,
        updated_at = NOW()
    WHERE id = p_sender_account_id;

    UPDATE public.accounts
    SET balance = balance + p_amount,
        updated_at = NOW()
    WHERE id = p_receiver_account_id;

    -- 6. Registro no Ledger
    INSERT INTO public.transactions (
        idempotency_key,
        sender_account_id,
        receiver_account_id,
        amount,
        transaction_type,
        description,
        status
    ) VALUES (
        p_idempotency_key,
        p_sender_account_id,
        p_receiver_account_id,
        p_amount,
        'TRANSFER',
        p_description,
        'COMPLETED'
    )
    RETURNING id INTO v_new_tx_id;

    RETURN jsonb_build_object(
        'transaction_id', v_new_tx_id,
        'idempotency_key', p_idempotency_key,
        'sender_account_id', p_sender_account_id,
        'receiver_account_id', p_receiver_account_id,
        'amount', p_amount,
        'sender_new_balance', v_new_sender_balance,
        'status', 'COMPLETED',
        'idempotent_replay', FALSE,
        'created_at', NOW()
    );
END;
$$;

-- =============================================================================
-- FUNÇÃO RPC 2: DEPÓSITO / AJUSTE ATÔMICO DE SALDO COM LEDGER
-- =============================================================================
CREATE OR REPLACE FUNCTION public.execute_atomic_balance_change(
    p_account_id UUID,
    p_delta NUMERIC(15, 2),
    p_transaction_type VARCHAR(30),
    p_idempotency_key VARCHAR(64),
    p_description VARCHAR(255),
    p_metadata JSONB DEFAULT '{}'::jsonb
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_existing_tx public.transactions%ROWTYPE;
    v_account public.accounts%ROWTYPE;
    v_new_balance NUMERIC(15, 2);
    v_tx_id UUID;
    v_sender UUID := NULL;
    v_receiver UUID := NULL;
BEGIN
    IF p_delta = 0.00 OR p_delta IS NULL THEN
        RAISE EXCEPTION 'INVALID_AMOUNT: A variação de saldo não pode ser zero.';
    END IF;

    SELECT * INTO v_existing_tx
    FROM public.transactions
    WHERE idempotency_key = p_idempotency_key;

    IF FOUND THEN
        SELECT balance INTO v_new_balance FROM public.accounts WHERE id = p_account_id;
        RETURN jsonb_build_object(
            'transaction_id', v_existing_tx.id,
            'idempotency_key', v_existing_tx.idempotency_key,
            'account_id', p_account_id,
            'amount', v_existing_tx.amount,
            'new_balance', v_new_balance,
            'transaction_type', v_existing_tx.transaction_type,
            'status', v_existing_tx.status,
            'idempotent_replay', TRUE,
            'created_at', v_existing_tx.created_at
        );
    END IF;

    SELECT * INTO v_account FROM public.accounts WHERE id = p_account_id FOR UPDATE;

    IF v_account.id IS NULL THEN
        RAISE EXCEPTION 'ACCOUNT_NOT_FOUND: Conta não encontrada.';
    END IF;

    IF v_account.status <> 'ACTIVE' THEN
        RAISE EXCEPTION 'ACCOUNT_INACTIVE: Conta não está ativa.';
    END IF;

    v_new_balance := v_account.balance + p_delta;

    IF v_new_balance < 0.00 THEN
        RAISE EXCEPTION 'INSUFFICIENT_FUNDS: Saldo insuficiente para a operação.';
    END IF;

    UPDATE public.accounts
    SET balance = v_new_balance,
        updated_at = NOW()
    WHERE id = p_account_id;

    IF p_delta < 0 THEN
        v_sender := p_account_id;
    ELSE
        v_receiver := p_account_id;
    END IF;

    INSERT INTO public.transactions (
        idempotency_key,
        sender_account_id,
        receiver_account_id,
        amount,
        transaction_type,
        description,
        status,
        metadata
    ) VALUES (
        p_idempotency_key,
        v_sender,
        v_receiver,
        ABS(p_delta),
        p_transaction_type,
        p_description,
        'COMPLETED',
        COALESCE(p_metadata, '{}'::jsonb)
    )
    RETURNING id INTO v_tx_id;

    RETURN jsonb_build_object(
        'transaction_id', v_tx_id,
        'idempotency_key', p_idempotency_key,
        'account_id', p_account_id,
        'amount', ABS(p_delta),
        'new_balance', v_new_balance,
        'transaction_type', p_transaction_type,
        'status', 'COMPLETED',
        'idempotent_replay', FALSE,
        'created_at', NOW()
    );
END;
$$;

-- Permissões restritas apenas ao service_role para execução das RPCs financeiras
REVOKE ALL ON FUNCTION public.execute_atomic_transfer(UUID, UUID, NUMERIC, VARCHAR, VARCHAR) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.execute_atomic_transfer(UUID, UUID, NUMERIC, VARCHAR, VARCHAR) TO service_role;

REVOKE ALL ON FUNCTION public.execute_atomic_balance_change(UUID, NUMERIC, VARCHAR, VARCHAR, VARCHAR, JSONB) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.execute_atomic_balance_change(UUID, NUMERIC, VARCHAR, VARCHAR, VARCHAR, JSONB) TO service_role;

-- Seed inicial de produtos financeiros
INSERT INTO public.financial_products (code, name, category, annual_yield_rate, min_investment, liquidity, risk_level)
VALUES
    ('CDB_LIQ_DIARIA_100', 'CDB Liquidez Diária 100% CDI', 'FIXED_INCOME', 0.1125, 10.00, 'DAILY', 'LOW'),
    ('CAIXINHA_RESERVA', 'Caixinha Reserva de Emergência', 'SAVINGS_BOX', 0.1075, 1.00, 'DAILY', 'LOW'),
    ('LCI_90D_ISENTA', 'LCI Imobiliário 90 Dias (Isento IR)', 'FIXED_INCOME', 0.1050, 500.00, 'MATURITY_90D', 'LOW')
ON CONFLICT (code) DO NOTHING;
