import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime

# --- 1. CONFIGURAÇÃO DA PÁGINA ---
st.set_page_config(page_title="Gestor 3D Pro", layout="wide", page_icon="🖨️", initial_sidebar_state="expanded")

# --- 2. BANCO DE DADOS ---
def init_db():
    conn = sqlite3.connect('gestor3d.db')
    c = conn.cursor()
    
    # Tabelas
    c.execute('''CREATE TABLE IF NOT EXISTS filamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, marca TEXT, tipo TEXT, cor TEXT,
        peso_total REAL, peso_atual REAL, preco_rolo REAL, limite_alerta REAL
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS impressoras (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT, potencia_watts REAL, 
        custo_manutencao_hora REAL, velocidade REAL
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS orcamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, data_criacao TEXT, cliente TEXT, nome_peca TEXT,
        impressora_id INTEGER, filamento_id INTEGER, peso_estimado REAL, tempo_horas REAL,
        custo_energia REAL, custo_filamento REAL, custo_extra REAL, preco_final REAL, lucro_estimado REAL,
        status TEXT DEFAULT 'Pendente'
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS configs (chave TEXT PRIMARY KEY, valor REAL)''')
    
    # --- MIGRAÇÕES AUTOMÁTICAS ---
    try: c.execute("ALTER TABLE orcamentos ADD COLUMN margem_aplicada REAL DEFAULT 0")
    except: pass
    try: c.execute("ALTER TABLE impressoras ADD COLUMN velocidade REAL DEFAULT 60")
    except: pass
        
    conn.commit()
    conn.close()

def run_query(query, params=(), return_data=False):
    conn = sqlite3.connect('gestor3d.db')
    c = conn.cursor()
    try:
        c.execute(query, params)
        if return_data:
            data = c.fetchall()
            return data
        conn.commit()
    except Exception as e:
        st.error(f"Erro BD: {e}")
    finally:
        conn.close()

init_db()

# --- 3. CÁLCULOS ---
def calcular_custos(potencia_watts, preco_kwh, tempo_horas, peso_g, preco_rolo, peso_rolo_total, manutencao_hora, margem_lucro, outros_custos):
    consumo_kwh = (potencia_watts / 1000) * tempo_horas
    custo_energia = consumo_kwh * preco_kwh
    custo_grama = preco_rolo / peso_rolo_total
    custo_material = peso_g * custo_grama
    custo_manutencao = tempo_horas * manutencao_hora
    custo_total = custo_energia + custo_material + custo_manutencao + outros_custos
    preco_venda = custo_total * (1 + (margem_lucro / 100))
    lucro = preco_venda - custo_total
    return custo_energia, custo_material, custo_total, preco_venda, lucro

def aprovar_orcamento(orcamento_id, filamento_id, peso_usado):
    run_query("UPDATE orcamentos SET status = 'Aprovado' WHERE id = ?", (orcamento_id,))
    run_query("UPDATE filamentos SET peso_atual = peso_atual - ? WHERE id = ?", (peso_usado, filamento_id))

# --- 4. FUNÇÃO DE DETALHES ---
def exibir_tela_detalhes(oid):
    dados = run_query("""
        SELECT 
            o.id, o.data_criacao, o.cliente, o.nome_peca,       
            o.impressora_id, o.filamento_id,                    
            o.peso_estimado, o.tempo_horas,                     
            o.custo_energia, o.custo_filamento, o.custo_extra,  
            o.preco_final, o.lucro_estimado,                    
            o.margem_aplicada, o.status,                        
            i.nome,                                             
            f.marca, f.tipo, f.cor, f.id                        
        FROM orcamentos o
        JOIN impressoras i ON o.impressora_id = i.id
        JOIN filamentos f ON o.filamento_id = f.id
        WHERE o.id = ?
    """, (oid,), return_data=True)
    
    if dados:
        d = dados[0]
        
        col_voltar, col_tit = st.columns([1, 10])
        if col_voltar.button("⬅️ Voltar"):
            st.session_state['orcamento_selecionado'] = None
            st.rerun()
            
        col_tit.title(f"Detalhes: {d[2]}")
        st.divider()

        c1, c2 = st.columns([2, 1])
        with c1:
            st.subheader("📋 Dados Técnicos")
            with st.container(border=True):
                ca, cb = st.columns(2)
                ca.markdown(f"**Impressora:**\n{d[15]}")
                cb.markdown(f"**Material:**\n{d[17]} {d[16]} ({d[18]})")
                st.write("")
                cc, cd = st.columns(2)
                cc.markdown(f"**Peso:** {d[6]}g")
                cd.markdown(f"**Tempo:** {d[7]}h")

            st.subheader("💰 Custos")
            with st.container(border=True):
                st.markdown(f"Filamento: **R$ {d[9]:.2f}**")
                st.markdown(f"Energia: **R$ {d[8]:.2f}**")
                st.markdown(f"Extras: **R$ {d[10]:.2f}**")
                st.divider()
                st.markdown(f"#### Total: R$ {(d[9]+d[8]+d[10]):.2f}")

        with c2:
            st.subheader("💵 Financeiro")
            with st.container(border=True):
                marg = d[13] if d[13] else 0
                st.metric("Margem", f"{marg}%")
                st.metric("Preço Final", f"R$ {d[11]:.2f}")
                st.metric("Lucro", f"R$ {d[12]:.2f}", delta="Lucro")
            
            st.subheader("⚙️ Ações")
            with st.container(border=True):
                st.write(f"Status: **{d[14]}**")
                
                if d[14] == "Pendente":
                    # TRAVA DE ESTOQUE
                    est_query = run_query("SELECT peso_atual FROM filamentos WHERE id=?", (d[19],), return_data=True)
                    estoque_atual = est_query[0][0] if est_query else 0
                    
                    if estoque_atual >= d[6]:
                        st.info(f"✅ Estoque: {estoque_atual:.0f}g")
                        if st.button("✅ Aprovar", use_container_width=True):
                            aprovar_orcamento(oid, d[19], d[6])
                            st.success("Aprovado!"); st.rerun()
                    else:
                        st.error(f"🚫 Falta Material! (Tem {estoque_atual:.0f}g)")
                        st.warning("Reabasteça o estoque para aprovar.")
                    
                    if st.button("❌ Cancelar", use_container_width=True):
                        run_query("UPDATE orcamentos SET status='Cancelado' WHERE id=?", (oid,)); st.rerun()

# --- 5. NAVEGAÇÃO ---
if 'orcamento_selecionado' not in st.session_state:
    st.session_state['orcamento_selecionado'] = None

def reset_selecao(): st.session_state['orcamento_selecionado'] = None

st.sidebar.title("Gestor 3D")
menu = st.sidebar.radio(
    "Menu Principal", 
    ["Dashboard", "Calculadora & Orçamentos", "Relatórios", "Estoque (Filamentos)", "Impressoras", "Configurações"],
    on_change=reset_selecao
)

# --- 6. PÁGINAS ---

if st.session_state['orcamento_selecionado']:
    exibir_tela_detalhes(st.session_state['orcamento_selecionado'])

else:
    if menu == "Dashboard":
        st.header("📊 Painel de Controle")
        
        # ALERTA DE ESTOQUE BAIXO
        alertas = run_query("SELECT marca, tipo, cor, peso_atual FROM filamentos WHERE peso_atual <= 150", return_data=True)
        if alertas:
            st.error("⚠️ ATENÇÃO: Estoque Crítico")
            for a in alertas:
                st.warning(f"**{a[1]} {a[0]} ({a[2]})**: Restam apenas **{a[3]:.0f}g**")
            st.divider()
        
        dados = run_query("SELECT count(*), sum(lucro_estimado) FROM orcamentos WHERE status='Aprovado'", return_data=True)
        qtd, luc = dados[0]
        luc = luc if luc else 0.0
        
        k1, k2 = st.columns(2)
        k1.metric("Vendas Aprovadas", qtd)
        k2.metric("Lucro Total", f"R$ {luc:.2f}")
        
        st.divider()
        st.subheader("Pendentes")
        pend = run_query("SELECT id, cliente, preco_final FROM orcamentos WHERE status='Pendente'", return_data=True)
        if pend:
            for p in pend:
                with st.container(border=True):
                    c1, c2, c3 = st.columns([3,2,2])
                    c1.write(f"**{p[1]}**")
                    c2.write(f"R$ {p[2]:.2f}")
                    if c3.button("Ver Detalhes", key=f"d_ver_{p[0]}"):
                        st.session_state['orcamento_selecionado'] = p[0]
                        st.rerun()
        else: st.info("Tudo em dia!")

    elif menu == "Calculadora & Orçamentos":
        st.header("💰 Orçamentos")
        with st.expander("➕ Novo Orçamento"):
            imps = run_query("SELECT id, nome, potencia_watts, custo_manutencao_hora FROM impressoras", return_data=True)
            fils = run_query("SELECT id, marca, tipo, cor, peso_total, peso_atual, preco_rolo FROM filamentos WHERE peso_atual>10", return_data=True)
            kwh_v = run_query("SELECT valor FROM configs WHERE chave='preco_kwh'", return_data=True)
            val_kwh = kwh_v[0][0] if kwh_v else 0.85

            if imps and fils:
                c1,c2 = st.columns(2)
                isel = c1.selectbox("Impressora", imps, format_func=lambda x: x[1])
                fsel = c2.selectbox("Filamento", fils, format_func=lambda x: f"{x[2]} {x[1]} {x[3]}")
                c3,c4,c5 = st.columns(3)
                peso = c3.number_input("Peso (g)", 50)
                tempo = c4.number_input("Tempo (h)", 2.0)
                margem = c5.number_input("Margem (%)", 30.0)
                
                ce, cm, ct, pv, lu = calcular_custos(isel[2], val_kwh, tempo, peso, fsel[6], fsel[4], isel[3], margem, 0)
                st.info(f"Custo: R$ {ct:.2f} | Venda: R$ {pv:.2f} | Lucro: R$ {lu:.2f}")
                
                cli = st.text_input("Cliente")
                if st.button("Salvar"):
                    run_query("INSERT INTO orcamentos (data_criacao, cliente, nome_peca, impressora_id, filamento_id, peso_estimado, tempo_horas, custo_energia, custo_filamento, custo_extra, preco_final, lucro_estimado, margem_aplicada) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), cli, "Peça 3D", isel[0], fsel[0], peso, tempo, ce, cm, 0, pv, lu, margem))
                    st.success("Salvo!"); st.rerun()
            else: st.warning("Cadastre impressoras/filamentos.")

        st.divider()
        orcs = run_query("SELECT id, cliente, peso_estimado, preco_final, status FROM orcamentos ORDER BY id DESC", return_data=True)
        if orcs:
            c1,c2,c3,c4,c5 = st.columns([2,1,1,1,1])
            c1.markdown("**CLIENTE**"); c2.markdown("**PESO**"); c3.markdown("**VALOR**"); c4.markdown("**STATUS**"); c5.markdown("**AÇÃO**")
            st.divider()
            for row in orcs:
                oid, cli, pe, pr, stt = row
                with st.container(border=True):
                    c1,c2,c3,c4,c5 = st.columns([2,1,1,1,1])
                    c1.write(cli); c2.write(f"{pe}g"); c3.write(f"R$ {pr:.2f}")
                    if stt=="Pendente": c4.warning(stt)
                    elif stt=="Aprovado": c4.success(stt)
                    else: c4.error(stt)
                    if c5.button("Detalhes", key=f"btn_{oid}"):
                        st.session_state['orcamento_selecionado'] = oid
                        st.rerun()

    elif menu == "Relatórios":
        st.header("📈 Relatórios")
        conn = sqlite3.connect('gestor3d.db')
        df_fin = pd.read_sql_query("SELECT * FROM orcamentos WHERE status='Aprovado'", conn)
        
        if not df_fin.empty:
            total_fil = df_fin['custo_filamento'].sum()
            total_energia = df_fin['custo_energia'].sum()
            total_lucro = df_fin['lucro_estimado'].sum()
            
            c1, c2, c3 = st.columns(3)
            c1.metric("Gasto Filamento", f"R$ {total_fil:.2f}")
            c2.metric("Gasto Energia", f"R$ {total_energia:.2f}")
            c3.metric("Lucro Líquido", f"R$ {total_lucro:.2f}")
            
            st.divider()
            col_g1, col_g2 = st.columns(2)
            with col_g1:
                st.subheader("Lucro por Cliente")
                df_cli = df_fin.groupby('cliente')['lucro_estimado'].sum().sort_values(ascending=False)
                st.bar_chart(df_cli)
            with col_g2:
                st.subheader("Faturamento Mensal")
                df_fin['data_obj'] = pd.to_datetime(df_fin['data_criacao'], errors='coerce')
                df_fin = df_fin.dropna(subset=['data_obj'])
                if not df_fin.empty:
                    df_fin['mes'] = df_fin['data_obj'].dt.strftime('%Y-%m')
                    df_mes = df_fin.groupby('mes')[['preco_final', 'lucro_estimado']].sum()
                    st.line_chart(df_mes)
            st.divider()
            st.subheader("Análise de Custos")
            col_c1, col_c2 = st.columns(2)
            with col_c1:
                st.markdown("**Energia vs Filamento (Mensal)**")
                if not df_fin.empty:
                    df_custos = df_fin.groupby('mes')[['custo_energia', 'custo_filamento']].sum()
                    st.line_chart(df_custos)
            with col_c2:
                st.markdown("**Distribuição de Gastos**")
                df_comp = pd.DataFrame({
                    'Tipo': ['Filamento', 'Energia', 'Extras'],
                    'Total': [total_fil, total_energia, df_fin['custo_extra'].sum()]
                }).set_index('Tipo')
                st.bar_chart(df_comp)
        else:
            st.info("Sem dados aprovados.")
        conn.close()

    elif menu == "Estoque (Filamentos)":
        st.header("🧵 Estoque")
        with st.expander("Cadastrar"):
            with st.form("f_f"):
                c1,c2,c3=st.columns(3)
                m=c1.text_input("Marca"); t=c2.selectbox("Tipo",["PLA","ABS","PETG","TPU"]); co=c3.text_input("Cor")
                c4,c5=st.columns(2); pe=c4.number_input("Peso",1000); pr=c5.number_input("Preço",100.0)
                if st.form_submit_button("Salvar"):
                    run_query("INSERT INTO filamentos (marca,tipo,cor,peso_total,peso_atual,preco_rolo) VALUES (?,?,?,?,?,?)",(m,t,co,pe,pe,pr)); st.rerun()
        fils = run_query("SELECT * FROM filamentos ORDER BY id DESC", return_data=True)
        if fils:
            for f in fils:
                with st.container(border=True):
                    c1,c2,c3,c4=st.columns([3,2,2,1])
                    c1.write(f"**{f[2]} {f[1]}** - {f[3]}")
                    c2.progress(f[5]/f[4], text=f"{f[5]:.0f}g")
                    c3.write(f"R$ {f[6]/f[4]:.3f}/g")
                    if c4.button("🗑️", key=f"d_{f[0]}"):
                        run_query("DELETE FROM filamentos WHERE id=?",(f[0],)); st.rerun()

    elif menu == "Impressoras":
        st.header("🖨️ Impressoras")
        with st.expander("Cadastrar"):
            with st.form("i_f"):
                c1,c2 = st.columns(2)
                n = c1.text_input("Nome/Modelo")
                v = c2.number_input("Velocidade (mm/s)", value=60)
                c3,c4 = st.columns(2)
                w = c3.number_input("Watts", value=350)
                m = c4.number_input("R$/h", value=1.0)
                if st.form_submit_button("Salvar"):
                    run_query("INSERT INTO impressoras (nome,potencia_watts,custo_manutencao_hora, velocidade) VALUES (?,?,?,?)",(n,w,m,v))
                    st.rerun()
        imps = run_query("SELECT * FROM impressoras", return_data=True)
        if imps:
            c1,c2,c3,c4,c5 = st.columns([1,3,2,2,1])
            c1.markdown("**ID**"); c2.markdown("**MODELO**"); c3.markdown("**VEL**"); c4.markdown("**MANUT**"); c5.markdown("**AÇÃO**")
            st.divider()
            for i in imps:
                with st.container(border=True):
                     c1,c2,c3,c4,c5 = st.columns([1,3,2,2,1])
                     c1.write(f"#{i[0]}")
                     c2.write(i[1])
                     v_show = i[4] if len(i)>4 and i[4] else "?"
                     c3.write(f"{v_show} mm/s")
                     c4.write(f"R$ {i[3]:.2f}")
                     if c5.button("🗑️", key=f"del_imp_{i[0]}"):
                         run_query("DELETE FROM impressoras WHERE id=?", (i[0],))
                         st.rerun()

    elif menu == "Configurações":
        st.header("⚙️ Configurações")
        
        with st.container(border=True):
            st.subheader("Custos")
            k = run_query("SELECT valor FROM configs WHERE chave='preco_kwh'", return_data=True)
            v = k[0][0] if k else 0.85
            n = st.number_input("Preço da Energia (R$/kWh)", value=v, step=0.01)
            if st.button("💾 Salvar Valor kWh"):
                run_query("INSERT OR REPLACE INTO configs (chave,valor) VALUES ('preco_kwh',?)",(n,))
                st.success("Valor atualizado!")

        st.write("")
        st.write("")

        # --- ZONA DE PERIGO (LIMPAR DADOS) ---
        with st.expander("⚠️ Zona de Perigo (Apagar Dados)"):
            st.warning("Cuidado! Essas ações não podem ser desfeitas.")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("🗑️ Limpar Orçamentos", use_container_width=True):
                    run_query("DELETE FROM orcamentos")
                    run_query("DELETE FROM sqlite_sequence WHERE name='orcamentos'")
                    st.success("Histórico de vendas apagado!")
                    st.rerun()
            with c2:
                if st.button("☢️ RESET DE FÁBRICA", type="primary", use_container_width=True):
                    run_query("DELETE FROM orcamentos")
                    run_query("DELETE FROM filamentos")
                    run_query("DELETE FROM impressoras")
                    run_query("DELETE FROM sqlite_sequence")
                    st.toast("Sistema zerado com sucesso!")
                    st.rerun()