-- HanHub email connectors schema (self-service connect)
create table if not exists conn_accounts (
  id uuid primary key default gen_random_uuid(),
  user_id text not null,
  provider text not null,
  email text not null,
  enc_secret text,
  scopes text,
  status text not null default 'active',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists conn_accounts_user on conn_accounts (user_id, status);

create table if not exists conn_states (
  state text primary key,
  user_id text not null,
  provider text not null,
  created_at timestamptz not null default now()
);

create table if not exists conn_approvals (
  token text primary key,
  user_id text not null,
  account_id uuid,
  action text not null,
  payload jsonb,
  used boolean not null default false,
  expires_at timestamptz not null,
  created_at timestamptz not null default now()
);
