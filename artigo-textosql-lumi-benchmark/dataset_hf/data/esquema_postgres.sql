CREATE TABLE public.cid10 (
    codigo text NOT NULL,
    descricao text,
    capitulo text,
    descricao_capitulo text
);
ALTER TABLE public.cid10 OWNER TO dsa;
CREATE TABLE public.internacao (
    id_internacao bigint NOT NULL,
    uf_zi text,
    ano_cmpt text,
    mes_cmpt text,
    espec text,
    cgc_hosp text,
    n_aih text,
    ident text,
    cep text,
    munic_res text,
    nasc text,
    sexo text,
    uti_mes_in integer,
    uti_mes_an integer,
    uti_mes_al integer,
    uti_mes_to integer,
    marca_uti text,
    uti_int_in integer,
    uti_int_an integer,
    uti_int_al integer,
    uti_int_to integer,
    diar_acom integer,
    qt_diarias integer,
    proc_solic text,
    proc_rea text,
    val_sh numeric(16,2),
    val_sp numeric(16,2),
    val_sadt numeric(16,2),
    val_rn numeric(16,2),
    val_acomp numeric(16,2),
    val_ortp numeric(16,2),
    val_sangue numeric(16,2),
    val_sadtsr numeric(16,2),
    val_transp numeric(16,2),
    val_obsang numeric(16,2),
    val_ped1ac numeric(16,2),
    val_tot numeric(16,2),
    val_uti numeric(16,2),
    us_tot numeric(16,2),
    dt_inter text,
    dt_saida text,
    diag_princ text,
    diag_secun text,
    cobranca text,
    natureza text,
    nat_jur text,
    gestao text,
    rubrica integer,
    ind_vdrl text,
    munic_mov text,
    cod_idade text,
    idade integer,
    dias_perm integer,
    morte integer,
    nacional text,
    num_proc text,
    car_int text,
    tot_pt_sp integer,
    cpf_aut text,
    homonimo text,
    num_filhos integer,
    instru text,
    cid_notif text,
    contracep1 text,
    contracep2 text,
    gestrisco text,
    insc_pn text,
    seq_aih5 text,
    cbor text,
    cnaer text,
    vincprev text,
    gestor_cod text,
    gestor_tp text,
    gestor_cpf text,
    gestor_dt text,
    cnes text,
    cnpj_mant text,
    infehosp text,
    cid_asso text,
    cid_morte text,
    complex text,
    financ text,
    faec_tp text,
    regct text,
    raca_cor text,
    etnia text,
    sequencia integer,
    remessa text,
    aud_just text,
    sis_just text,
    val_sh_fed numeric(16,2),
    val_sp_fed numeric(16,2),
    val_sh_ges numeric(16,2),
    val_sp_ges numeric(16,2),
    val_uci numeric(16,2),
    marca_uci text,
    diagsec1 text,
    diagsec2 text,
    diagsec3 text,
    diagsec4 text,
    diagsec5 text,
    diagsec6 text,
    diagsec7 text,
    diagsec8 text,
    diagsec9 text,
    tpdisec1 text,
    tpdisec2 text,
    tpdisec3 text,
    tpdisec4 text,
    tpdisec5 text,
    tpdisec6 text,
    tpdisec7 text,
    tpdisec8 text,
    tpdisec9 text,
    fonte_orc text,
    arquivo text,
    competencia text
);
ALTER TABLE public.internacao OWNER TO dsa;
CREATE SEQUENCE public.internacao_id_internacao_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
ALTER SEQUENCE public.internacao_id_internacao_seq OWNER TO dsa;
ALTER SEQUENCE public.internacao_id_internacao_seq OWNED BY public.internacao.id_internacao;
CREATE TABLE public.municipio (
    cod_ibge text NOT NULL,
    nome text,
    uf text
);
ALTER TABLE public.municipio OWNER TO dsa;
CREATE TABLE public.procedimento (
    codigo text NOT NULL,
    nome text,
    complexidade text,
    sexo text,
    vl_sh numeric,
    vl_sa numeric,
    vl_sp numeric,
    competencia text
);
ALTER TABLE public.procedimento OWNER TO dsa;
ALTER TABLE ONLY public.internacao ALTER COLUMN id_internacao SET DEFAULT nextval('public.internacao_id_internacao_seq'::regclass);
ALTER TABLE ONLY public.cid10
    ADD CONSTRAINT cid10_pkey PRIMARY KEY (codigo);
ALTER TABLE ONLY public.internacao
    ADD CONSTRAINT internacao_pkey PRIMARY KEY (id_internacao);
ALTER TABLE ONLY public.municipio
    ADD CONSTRAINT municipio_pkey PRIMARY KEY (cod_ibge);
ALTER TABLE ONLY public.procedimento
    ADD CONSTRAINT procedimento_pkey PRIMARY KEY (codigo);
CREATE INDEX idx_ano_cmpt ON public.internacao USING btree (ano_cmpt);
CREATE INDEX idx_cnes ON public.internacao USING btree (cnes);
CREATE INDEX idx_diag_princ ON public.internacao USING btree (diag_princ);
CREATE INDEX idx_dt_inter ON public.internacao USING btree (dt_inter);
CREATE INDEX idx_mes_cmpt ON public.internacao USING btree (mes_cmpt);
CREATE INDEX idx_munic_mov ON public.internacao USING btree (munic_mov);
CREATE INDEX idx_munic_res ON public.internacao USING btree (munic_res);
CREATE INDEX idx_proc_rea ON public.internacao USING btree (proc_rea);
\unrestrict qfH9H0O6ssyuf7WCVd7YByFaTHHUooSTMbwUJapMFacTwibzJo4MhP80TDOTRBd
