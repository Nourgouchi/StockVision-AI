CREATE TABLE public.sales (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_nbr smallint NOT NULL CHECK (store_nbr > 0),
    item_nbr integer NOT NULL CHECK (item_nbr > 0),
    sale_date date NOT NULL,
    units numeric(12, 3) NOT NULL CHECK (units >= 0),
    onpromotion boolean NOT NULL DEFAULT false,
    inserted_at timestamptz NOT NULL DEFAULT now(),
    source text NOT NULL DEFAULT 'simulation' CHECK (source = 'simulation')
);
