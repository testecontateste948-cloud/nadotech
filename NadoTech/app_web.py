"""
Interface web da NadoTech - Login, Cadastro de Clientes, Entrada/Saída de Peças
"""
import sqlite3
import os
import logging
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from io import BytesIO

# Suprimir logs do Flask/Werkzeug
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'nado-tech-secret-key-2024')

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'oficina.db')
ADMIN_IDS = [6118963180]


def init_db():
    """Garante que as tabelas existem (usa o mesmo banco do bot)."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Tabela clientes original
    c.execute('''CREATE TABLE IF NOT EXISTS clientes
        (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, telefone TEXT NOT NULL,
         tipo_servico TEXT NOT NULL, valor REAL, foto_id TEXT, data_registro TEXT, balconista_id INTEGER)''')
    
    # Adicionar novas colunas à tabela clientes (se não existirem)
    try:
        c.execute("ALTER TABLE clientes ADD COLUMN observacoes TEXT")
        print("✅ Coluna 'observacoes' adicionada à tabela clientes")
    except sqlite3.OperationalError:
        # Coluna já existe
        pass
    
    try:
        c.execute("ALTER TABLE clientes ADD COLUMN data_entrega TEXT")
        print("✅ Coluna 'data_entrega' adicionada à tabela clientes")
    except sqlite3.OperationalError:
        # Coluna já existe
        pass
    
    # Resto das tabelas...
    c.execute('''CREATE TABLE IF NOT EXISTS pecas
        (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, quantidade INTEGER NOT NULL,
         valor REAL, data_movimento TEXT, tipo_movimento TEXT, balconista_id INTEGER)''')
    
    try:
        c.execute("ALTER TABLE pecas ADD COLUMN valor REAL")
    except sqlite3.OperationalError:
        pass
        
    c.execute('''CREATE TABLE IF NOT EXISTS balconistas
        (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER UNIQUE NOT NULL, nome TEXT NOT NULL, ativo INTEGER DEFAULT 1)''')
    
    # Tabela de produtos para venda
    c.execute('''CREATE TABLE IF NOT EXISTS produtos
        (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE, 
         valor_unitario REAL NOT NULL, estoque INTEGER DEFAULT 0, 
         data_cadastro TEXT, balconista_id INTEGER)''')
    
    # Tabela de vendas
    c.execute('''CREATE TABLE IF NOT EXISTS vendas
        (id INTEGER PRIMARY KEY AUTOINCREMENT, produto_id INTEGER NOT NULL,
         quantidade INTEGER NOT NULL, valor_total REAL NOT NULL,
         data_venda TEXT, balconista_id INTEGER,
         FOREIGN KEY(produto_id) REFERENCES produtos(id))''')
    
    # Tabela de feedback_clientes
    c.execute('''CREATE TABLE IF NOT EXISTS feedback_clientes
        (id INTEGER PRIMARY KEY AUTOINCREMENT,
         nome TEXT NOT NULL,
         telefone TEXT NOT NULL,
         servico TEXT NOT NULL,
         valor REAL,
         avaliacao TEXT NOT NULL,
         status TEXT NOT NULL,
         data_registro TEXT NOT NULL,
         balconista_id INTEGER NOT NULL,
         concluido_em TEXT,
         garantia_dias INTEGER DEFAULT 90)''')
    
    conn.commit()
    conn.close()
    print("✅ Banco de dados inicializado com sucesso!")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def check_login(user_id_str):
    """Retorna (True, nome, is_admin) se ID válido, senão (False, None, False)"""
    try:
        user_id = int(user_id_str)
    except (ValueError, TypeError):
        return False, None, False

    if user_id in ADMIN_IDS:
        return True, "Administrador", True

    conn = get_db()
    row = conn.execute(
        "SELECT nome FROM balconistas WHERE user_id = ? AND ativo = 1",
        (user_id,)
    ).fetchone()
    conn.close()
    if row:
        return True, row['nome'], False
    return False, None, False


def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user_id = request.form.get('user_id', '').strip()
        if not user_id:
            flash('Informe seu ID do Telegram.', 'error')
            return render_template('login.html')
        ok, nome, is_admin = check_login(user_id)
        if ok:
            session['user_id'] = int(user_id)
            session['nome'] = nome
            session['is_admin'] = is_admin
            flash(f'Bem-vindo(a), {nome}!', 'success')
            return redirect(url_for('dashboard'))
        flash('ID não encontrado. Verifique seu ID no Telegram (@userinfobot).', 'error')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Você saiu do sistema.', 'info')
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')


@app.route('/clientes', methods=['GET', 'POST'])
@login_required
def clientes():
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        telefone = request.form.get('telefone', '').strip()
        tipo_servico = request.form.get('tipo_servico', '').strip()
        observacoes = request.form.get('observacoes', '').strip()
        data_entrega = request.form.get('data_entrega', '')
        
        try:
            valor_str = request.form.get('valor', '0').strip()
            valor_str = valor_str.replace('.', '').replace(',', '.')
            valor = float(valor_str) if valor_str else 0
        except (ValueError, TypeError):
            valor = 0
            
        if not nome or not telefone or not tipo_servico:
            flash('Preencha nome, telefone e tipo de serviço.', 'error')
        else:
            conn = get_db()
            conn.execute('''INSERT INTO clientes 
                (nome, telefone, tipo_servico, valor, foto_id, data_registro, balconista_id, observacoes, data_entrega)
                VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?)''',
                (nome, telefone, tipo_servico, valor,
                 datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 
                 session['user_id'], observacoes, data_entrega))
            conn.commit()
            
            flash(f'Cliente {nome} registrado com sucesso!', 'success')
            return redirect(url_for('clientes'))
    
    # Buscar últimos 5 clientes para mostrar na lista
    conn = get_db()
    recentes = conn.execute('''
        SELECT nome, tipo_servico, valor, data_registro 
        FROM clientes 
        ORDER BY data_registro DESC 
        LIMIT 5
    ''').fetchall()
    conn.close()
    
    return render_template('cliente.html', recentes=recentes)

# Adicione esta função no app_web.py para disponibilizar a função now() nos templates
@app.context_processor
def utility_processor():
    return {
        'now': datetime.now
    }

@app.route('/pecas/entrada', methods=['GET', 'POST'])
@login_required
def pecas_entrada():
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        try:
            quantidade = int(request.form.get('quantidade', 0))
        except (ValueError, TypeError):
            quantidade = 0
        try:
            valor = float(request.form.get('valor', '0').replace(',', '.'))
        except (ValueError, TypeError):
            valor = 0
        if not nome or quantidade <= 0:
            flash('Informe o nome da peça e quantidade maior que zero.', 'error')
        elif valor < 0:
            flash('O valor deve ser maior ou igual a zero.', 'error')
        else:
            conn = get_db()
            conn.execute('''INSERT INTO pecas 
                (nome, quantidade, valor, data_movimento, tipo_movimento, balconista_id)
                VALUES (?, ?, ?, ?, ?, ?)''',
                (nome, quantidade, valor,
                 datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 'entrada', session['user_id']))
            conn.commit()
            conn.close()
            flash(f'Entrada de {quantidade} unidade(s) de {nome} - R$ {valor:.2f} registrada!', 'success')
            return redirect(url_for('pecas_entrada'))
    return render_template('peca.html', tipo='entrada')


@app.route('/pecas/saida', methods=['GET', 'POST'])
@login_required
def pecas_saida():
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        try:
            quantidade = int(request.form.get('quantidade', 0))
        except (ValueError, TypeError):
            quantidade = 0
        if not nome or quantidade <= 0:
            flash('Informe o nome da peça e quantidade maior que zero.', 'error')
        else:
            conn = get_db()
            estoque = conn.execute(
                "SELECT COALESCE(SUM(quantidade), 0) FROM pecas WHERE nome = ?", (nome,)
            ).fetchone()[0]
            if estoque < quantidade:
                conn.close()
                flash(f'Estoque insuficiente! Disponível: {estoque}', 'error')
                return render_template('peca.html', tipo='saida')
            conn.execute('''INSERT INTO pecas 
                (nome, quantidade, valor, data_movimento, tipo_movimento, balconista_id)
                VALUES (?, ?, ?, ?, ?, ?)''',
                (nome, -quantidade, None,
                 datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 'saida', session['user_id']))
            conn.commit()
            conn.close()
            flash(f'Saída de {quantidade} unidade(s) de {nome} registrada!', 'success')
            return redirect(url_for('pecas_saida'))
    return render_template('peca.html', tipo='saida')


@app.route('/produtos/cadastrar', methods=['GET', 'POST'])
@login_required
def produtos_cadastrar():
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        try:
            valor_unitario = float(request.form.get('valor', '0').replace(',', '.'))
        except (ValueError, TypeError):
            valor_unitario = 0
        try:
            quantidade = int(request.form.get('quantidade', 0))
        except (ValueError, TypeError):
            quantidade = 0
        
        if not nome:
            flash('Informe o nome do produto.', 'error')
        elif valor_unitario < 0:
            flash('O valor deve ser positivo.', 'error')
        elif quantidade < 0:
            flash('A quantidade deve ser não negativa.', 'error')
        else:
            conn = get_db()
            try:
                conn.execute('''INSERT INTO produtos 
                    (nome, valor_unitario, estoque, data_cadastro, balconista_id)
                    VALUES (?, ?, ?, ?, ?)''',
                    (nome, valor_unitario, quantidade,
                     datetime.now().strftime("%Y-%m-%d %H:%M:%S"), session['user_id']))
                conn.commit()
                flash(f'Produto {nome} cadastrado com sucesso! Estoque: {quantidade}, Valor: R$ {valor_unitario:.2f}', 'success')
            except sqlite3.IntegrityError:
                flash(f'Produto já cadastrado: {nome}', 'error')
            finally:
                conn.close()
            return redirect(url_for('produtos_cadastrar'))
    return render_template('cadastrar_produto.html')


@app.route('/produtos/vender', methods=['GET', 'POST'])
@login_required
def produtos_vender():
    conn = get_db()
    
    if request.method == 'POST':
        produto_id = request.form.get('produto_id')
        try:
            quantidade = int(request.form.get('quantidade', 0))
        except (ValueError, TypeError):
            quantidade = 0
        
        if not produto_id or quantidade <= 0:
            flash('Selecione um produto e informe quantidade válida.', 'error')
        else:
            produto = conn.execute("SELECT * FROM produtos WHERE id = ?", (produto_id,)).fetchone()
            
            if not produto:
                flash('Produto não encontrado.', 'error')
            elif produto['estoque'] < quantidade:
                flash(f'Estoque insuficiente! Disponível: {produto["estoque"]}', 'error')
            else:
                valor_total = produto['valor_unitario'] * quantidade
                
                # Registrar venda
                conn.execute('''INSERT INTO vendas 
                    (produto_id, quantidade, valor_total, data_venda, balconista_id)
                    VALUES (?, ?, ?, ?, ?)''',
                    (produto_id, quantidade, valor_total,
                     datetime.now().strftime("%Y-%m-%d %H:%M:%S"), session['user_id']))
                
                # Atualizar estoque
                conn.execute('''UPDATE produtos 
                    SET estoque = estoque - ? WHERE id = ?''',
                    (quantidade, produto_id))
                
                conn.commit()
                conn.close()
                
                flash(f'Venda realizada! {quantidade}x {produto["nome"]} - Total: R$ {valor_total:.2f}', 'success')
                return redirect(url_for('produtos_vender'))
    
    # GET: listar produtos disponíveis
    produtos = conn.execute('''SELECT * FROM produtos ORDER BY nome''').fetchall()
    conn.close()
    return render_template('vender_produto.html', produtos=produtos)


@app.route('/produtos/estoque')
@login_required
def produtos_estoque():
    conn = get_db()
    produtos = conn.execute('''SELECT * FROM produtos ORDER BY nome''').fetchall()
    conn.close()
    return render_template('estoque_produto.html', produtos=produtos)

@app.route('/diagnostico/servicos')
@login_required
def diagnostico_servicos():
    """Página de diagnóstico dos serviços realizados"""
    conn = get_db()
    
    # Parâmetros de filtro
    data_inicio = request.args.get('data_inicio', '')
    data_fim = request.args.get('data_fim', '')
    balconista_id = request.args.get('balconista_id', '')
    tipo_servico = request.args.get('tipo_servico', '')
    
    # Construir query base
    query = """
        SELECT c.*, b.nome as balconista_nome 
        FROM clientes c
        LEFT JOIN balconistas b ON c.balconista_id = b.user_id
        WHERE 1=1
    """
    params = []
    
    if data_inicio:
        query += " AND DATE(c.data_registro) >= DATE(?)"
        params.append(data_inicio)
    
    if data_fim:
        query += " AND DATE(c.data_registro) <= DATE(?)"
        params.append(data_fim)
    
    if balconista_id:
        query += " AND c.balconista_id = ?"
        params.append(balconista_id)
    
    if tipo_servico:
        query += " AND c.tipo_servico LIKE ?"
        params.append(f'%{tipo_servico}%')
    
    query += " ORDER BY c.data_registro DESC"
    
    # Executar query principal
    servicos = conn.execute(query, params).fetchall()
    
    # Estatísticas
    stats_query = """
        SELECT 
            COUNT(*) as total_servicos,
            COALESCE(SUM(valor), 0) as valor_total,
            COUNT(DISTINCT balconista_id) as total_balconistas,
            COUNT(DISTINCT strftime('%Y-%m', data_registro)) as total_meses,
            COALESCE(AVG(valor), 0) as valor_medio
        FROM clientes
        WHERE 1=1
    """
    stats_params = []
    
    if data_inicio:
        stats_query += " AND DATE(data_registro) >= DATE(?)"
        stats_params.append(data_inicio)
    
    if data_fim:
        stats_query += " AND DATE(data_registro) <= DATE(?)"
        stats_params.append(data_fim)
    
    if balconista_id:
        stats_query += " AND balconista_id = ?"
        stats_params.append(balconista_id)
    
    if tipo_servico:
        stats_query += " AND tipo_servico LIKE ?"
        stats_params.append(f'%{tipo_servico}%')
    
    estatisticas = conn.execute(stats_query, stats_params).fetchone()
    
    # Buscar tipos de serviço únicos para o filtro
    tipos_servico = conn.execute(
        "SELECT DISTINCT tipo_servico FROM clientes ORDER BY tipo_servico"
    ).fetchall()
    
    # Buscar balconistas para o filtro
    balconistas = conn.execute(
        "SELECT user_id, nome FROM balconistas WHERE ativo = 1 ORDER BY nome"
    ).fetchall()
    
    conn.close()
    
    return render_template('diagnostico_servicos.html',
                         servicos=servicos,
                         estatisticas=estatisticas,
                         tipos_servico=tipos_servico,
                         balconistas=balconistas,
                         filtros={
                             'data_inicio': data_inicio,
                             'data_fim': data_fim,
                             'balconista_id': balconista_id,
                             'tipo_servico': tipo_servico
                         })

@app.route('/produtos/editar/<int:produto_id>', methods=['GET', 'POST'])

@app.route('/feedback/cliente', methods=['GET', 'POST'])
@login_required
def feedback_cliente():
    """Página de feedback detalhado para dispositivos de clientes"""
    
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        telefone = request.form.get('telefone', '').strip()
        servico = request.form.get('servico', '').strip()
        avaliacao = request.form.get('avaliacao', '').strip()
        status = request.form.get('status', 'Concluído')
        
        # Processar valor (aceita formato brasileiro)
        try:
            valor_str = request.form.get('valor', '0').strip()
            valor_str = valor_str.replace('.', '').replace(',', '.')
            valor = float(valor_str) if valor_str else 0
        except (ValueError, TypeError):
            valor = 0
        
        # Processar garantia (padrão 90 dias)
        try:
            garantia_dias = int(request.form.get('garantia_dias', 90))
        except (ValueError, TypeError):
            garantia_dias = 90
        
        if not nome or not telefone or not servico or not avaliacao:
            flash('Preencha todos os campos obrigatórios.', 'error')
        else:
            conn = get_db()
            
            # Criar tabela de feedback se não existir
            conn.execute('''CREATE TABLE IF NOT EXISTS feedback_clientes (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            nome TEXT NOT NULL,
                            telefone TEXT NOT NULL,
                            servico TEXT NOT NULL,
                            valor REAL,
                            avaliacao TEXT NOT NULL,
                            status TEXT NOT NULL,
                            data_registro TEXT NOT NULL,
                            balconista_id INTEGER NOT NULL,
                            concluido_em TEXT,
                            garantia_dias INTEGER DEFAULT 90
                        )''')
            
            # Inserir feedback
            conn.execute('''INSERT INTO feedback_clientes 
                (nome, telefone, servico, valor, avaliacao, status, data_registro, balconista_id, garantia_dias)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (nome, telefone, servico, valor, avaliacao, status,
                 datetime.now().strftime("%Y-%m-%d %H:%M:%S"), session['user_id'], garantia_dias))
            
            conn.commit()
            conn.close()
            
            flash(f'Feedback do cliente {nome} registrado com sucesso!', 'success')
            return redirect(url_for('feedback_cliente'))
    
    return render_template('feedback_cliente.html')

@login_required
def produtos_editar(produto_id):
    conn = get_db()
    
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        try:
            valor_unitario = float(request.form.get('valor', '0').replace(',', '.'))
        except (ValueError, TypeError):
            valor_unitario = 0
        try:
            quantidade = int(request.form.get('quantidade', 0))
        except (ValueError, TypeError):
            quantidade = 0
        
        if not nome:
            flash('Informe o nome do produto.', 'error')
        elif valor_unitario < 0:
            flash('O valor deve ser positivo.', 'error')
        elif quantidade < 0:
            flash('A quantidade deve ser não negativa.', 'error')
        else:
            try:
                conn.execute('''UPDATE produtos 
                    SET nome = ?, valor_unitario = ?, estoque = ?
                    WHERE id = ?''',
                    (nome, valor_unitario, quantidade, produto_id))
                conn.commit()
                flash(f'Produto {nome} atualizado com sucesso!', 'success')
                conn.close()
                return redirect(url_for('produtos_estoque'))
            except sqlite3.IntegrityError:
                flash(f'Já existe um produto com o nome {nome}', 'error')
                conn.close()
                return redirect(url_for('produtos_editar', produto_id=produto_id))
    
    # GET: buscar dados do produto
    produto = conn.execute("SELECT * FROM produtos WHERE id = ?", (produto_id,)).fetchone()
    conn.close()
    
    if not produto:
        flash('Produto não encontrado.', 'error')
        return redirect(url_for('produtos_estoque'))
    
    return render_template('editar_produto.html', produto=produto)

@app.route('/pecas/relatorio/pdf')
@login_required
def pecas_relatorio_pdf():
    """Gerar relatório PDF de movimentação de peças"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    
    conn = get_db()
    
    # Obter filtros da query string
    tipo_movimento = request.args.get('tipo_movimento', '')
    data_inicio = request.args.get('data_inicio', '')
    data_fim = request.args.get('data_fim', '')
    
    # Construir query com filtros
    query = """
        SELECT p.*, b.nome as balconista_nome 
        FROM pecas p
        LEFT JOIN balconistas b ON p.balconista_id = b.user_id
        WHERE 1=1
    """
    params = []
    
    if tipo_movimento:
        query += " AND p.tipo_movimento = ?"
        params.append(tipo_movimento)
    
    if data_inicio:
        query += " AND DATE(p.data_movimento) >= DATE(?)"
        params.append(data_inicio)
    
    if data_fim:
        query += " AND DATE(p.data_movimento) <= DATE(?)"
        params.append(data_fim)
    
    query += " ORDER BY p.data_movimento DESC"
    
    pecas = conn.execute(query, params).fetchall()
    
    # Estatísticas
    stats_query = """
        SELECT 
            COUNT(*) as total_movimentacoes,
            SUM(CASE WHEN tipo_movimento = 'entrada' THEN quantidade ELSE 0 END) as total_entradas,
            SUM(CASE WHEN tipo_movimento = 'saida' THEN quantidade ELSE 0 END) as total_saidas,
            COALESCE(SUM(CASE WHEN tipo_movimento = 'entrada' THEN valor ELSE 0 END), 0) as valor_total_entradas
        FROM pecas
        WHERE 1=1
    """
    stats_params = []
    
    if tipo_movimento:
        stats_query += " AND tipo_movimento = ?"
        stats_params.append(tipo_movimento)
    
    if data_inicio:
        stats_query += " AND DATE(data_movimento) >= DATE(?)"
        stats_params.append(data_inicio)
    
    if data_fim:
        stats_query += " AND DATE(data_movimento) <= DATE(?)"
        stats_params.append(data_fim)
    
    stats = conn.execute(stats_query, stats_params).fetchone()
    conn.close()
    
    # Criar documento PDF
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=0.5*inch, leftMargin=0.5*inch, topMargin=0.5*inch, bottomMargin=0.5*inch)
    
    elements = []
    styles = getSampleStyleSheet()
    
    # Título
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        textColor=colors.HexColor('#2196F3'),
        spaceAfter=12,
        alignment=TA_CENTER
    )
    
    elements.append(Paragraph("NadoTech - Relatório de Movimentação de Peças", title_style))
    elements.append(Spacer(1, 0.2*inch))
    
    # Data do relatório
    date_style = ParagraphStyle(
        'DateStyle',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.grey,
        alignment=TA_CENTER
    )
    elements.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y às %H:%M')}", date_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Filtros aplicados
    if tipo_movimento or data_inicio or data_fim:
        filter_text = "<b>Filtros Aplicados:</b> "
        filters = []
        if tipo_movimento:
            filtro_tipo = "Entrada" if tipo_movimento == 'entrada' else "Saída"
            filters.append(f"Tipo: {filtro_tipo}")
        if data_inicio:
            filters.append(f"Início: {data_inicio}")
        if data_fim:
            filters.append(f"Fim: {data_fim}")
        filter_text += " | ".join(filters)
        elements.append(Paragraph(filter_text, styles['Normal']))
        elements.append(Spacer(1, 0.2*inch))
    
    # Estatísticas
    stats_data = [
        ['Total de Movimentações', str(stats['total_movimentacoes'])],
        ['Total de Entradas', str(stats['total_entradas'])],
        ['Total de Saídas', str(stats['total_saidas'])],
        ['Valor Total das Entradas', f"R$ {stats['valor_total_entradas']:.2f}"]
    ]
    
    stats_table = Table(stats_data, colWidths=[3*inch, 1.5*inch])
    stats_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2196F3')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))
    elements.append(stats_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Tabela de movimentações
    elements.append(Paragraph(f"<b>Relação de Movimentações ({len(pecas)} registros)</b>", styles['Heading2']))
    elements.append(Spacer(1, 0.2*inch))
    
    # Cabeçalho da tabela
    table_data = [['Data', 'Peça', 'Tipo', 'Qtd', 'Valor Unit', 'Valor Total', 'Balconista']]
    
    for peca in pecas:
        data_formatada = peca['data_movimento'][:16].replace(' ', ' - ') if peca['data_movimento'] else 'N/A'
        tipo_formatado = "📥 Entrada" if peca['tipo_movimento'] == 'entrada' else "📤 Saída"
        valor_unit = f"R$ {peca['valor']:.2f}" if peca['valor'] else 'N/A'
        valor_total = f"R$ {peca['valor'] * peca['quantidade']:.2f}" if peca['valor'] and peca['tipo_movimento'] == 'entrada' else 'N/A'
        
        table_data.append([
            data_formatada,
            peca['nome'][:30] + '...' if len(peca['nome']) > 30 else peca['nome'],
            tipo_formatado,
            str(abs(peca['quantidade'])),
            valor_unit,
            valor_total,
            peca['balconista_nome'][:20] + '...' if peca['balconista_nome'] and len(peca['balconista_nome']) > 20 else (peca['balconista_nome'] or 'N/A')
        ])
    
    # Criar tabela
    table = Table(table_data, colWidths=[1.2*inch, 2*inch, 1*inch, 0.7*inch, 1*inch, 1.2*inch, 1.5*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#FF9800')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f5f5')]),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    elements.append(table)
    elements.append(Spacer(1, 0.2*inch))
    
    # Rodapé
    footer_style = ParagraphStyle(
        'FooterStyle',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.grey,
        alignment=TA_CENTER
    )
    elements.append(Paragraph("NadoTech - Sistema de Gestão de Oficina", footer_style))
    elements.append(Paragraph("Relatório gerado automaticamente", footer_style))
    
    # Build PDF
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'relatorio_pecas_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf'
    )

@app.route('/produtos/relatorio/pdf')
@login_required
def produtos_relatorio_pdf():
    """Gerar relatório PDF de estoque de produtos"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib.enums import TA_CENTER
    
    conn = get_db()
    produtos = conn.execute('''SELECT * FROM produtos ORDER BY nome''').fetchall()
    conn.close()
    
    # Calcular estatísticas
    total_produtos = len(produtos)
    total_itens_estoque = sum(p['estoque'] for p in produtos)
    valor_total_estoque = sum(p['valor_unitario'] * p['estoque'] for p in produtos)
    produtos_baixo_estoque = sum(1 for p in produtos if p['estoque'] < 5)
    
    # Criar documento PDF
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=0.5*inch, leftMargin=0.5*inch, topMargin=0.5*inch, bottomMargin=0.5*inch)
    
    elements = []
    styles = getSampleStyleSheet()
    
    # Título
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        textColor=colors.HexColor('#4CAF50'),
        spaceAfter=12,
        alignment=TA_CENTER
    )
    
    elements.append(Paragraph("NadoTech - Relatório de Estoque de Produtos", title_style))
    elements.append(Spacer(1, 0.2*inch))
    
    # Data do relatório
    date_style = ParagraphStyle(
        'DateStyle',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.grey,
        alignment=TA_CENTER
    )
    elements.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y às %H:%M')}", date_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Estatísticas
    stats_data = [
        ['Total de Produtos', str(total_produtos)],
        ['Total de Itens em Estoque', str(total_itens_estoque)],
        ['Valor Total em Estoque', f"R$ {valor_total_estoque:.2f}"],
        ['Produtos c/ Baixo Estoque (<5)', str(produtos_baixo_estoque)]
    ]
    
    stats_table = Table(stats_data, colWidths=[3*inch, 1.5*inch])
    stats_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4CAF50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))
    elements.append(stats_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Tabela de produtos
    elements.append(Paragraph(f"<b>Relação de Produtos ({len(produtos)} registros)</b>", styles['Heading2']))
    elements.append(Spacer(1, 0.2*inch))
    
    # Cabeçalho da tabela
    table_data = [['Produto', 'Valor Unit.', 'Estoque', 'Valor Total Estocado', 'Status']]
    
    for produto in produtos:
        valor_total = produto['valor_unitario'] * produto['estoque']
        status = "⚠️ Baixo" if produto['estoque'] < 5 else ("✅ Normal" if produto['estoque'] > 0 else "❌ Zerado")
        
        table_data.append([
            produto['nome'][:35] + '...' if len(produto['nome']) > 35 else produto['nome'],
            f"R$ {produto['valor_unitario']:.2f}",
            str(produto['estoque']),
            f"R$ {valor_total:.2f}",
            status
        ])
    
    # Criar tabela
    table = Table(table_data, colWidths=[2.5*inch, 1.2*inch, 1*inch, 1.8*inch, 1.2*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4CAF50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f5f5')]),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    elements.append(table)
    elements.append(Spacer(1, 0.2*inch))
    
    # Rodapé
    footer_style = ParagraphStyle(
        'FooterStyle',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.grey,
        alignment=TA_CENTER
    )
    elements.append(Paragraph("NadoTech - Sistema de Gestão de Oficina", footer_style))
    elements.append(Paragraph("Relatório gerado automaticamente", footer_style))
    
    # Build PDF
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'relatorio_produtos_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf'
    )

@app.route('/feedback/relatorio/pdf')
@login_required
def feedback_relatorio_pdf():
    """Gerar relatório PDF dos feedbacks"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    
    conn = get_db()
    
    # Obter filtros da query string
    status = request.args.get('status', '')
    data_inicio = request.args.get('data_inicio', '')
    data_fim = request.args.get('data_fim', '')
    
    # Construir query com filtros
    query = """
        SELECT f.*, b.nome as balconista_nome 
        FROM feedback_clientes f
        LEFT JOIN balconistas b ON f.balconista_id = b.user_id
        WHERE 1=1
    """
    params = []
    
    if status:
        query += " AND f.status = ?"
        params.append(status)
    
    if data_inicio:
        query += " AND DATE(f.data_registro) >= DATE(?)"
        params.append(data_inicio)
    
    if data_fim:
        query += " AND DATE(f.data_registro) <= DATE(?)"
        params.append(data_fim)
    
    query += " ORDER BY f.data_registro DESC"
    
    feedbacks = conn.execute(query, params).fetchall()
    
    # Estatísticas
    stats_query = """
        SELECT 
            COUNT(*) as total_feedbacks,
            COALESCE(SUM(valor), 0) as valor_total,
            SUM(CASE WHEN status = 'Concluído' THEN 1 ELSE 0 END) as concluidos,
            SUM(CASE WHEN status = 'Em andamento' THEN 1 ELSE 0 END) as em_andamento
        FROM feedback_clientes
        WHERE 1=1
    """
    stats_params = []
    
    if status:
        stats_query += " AND status = ?"
        stats_params.append(status)
    
    if data_inicio:
        stats_query += " AND DATE(data_registro) >= DATE(?)"
        stats_params.append(data_inicio)
    
    if data_fim:
        stats_query += " AND DATE(data_registro) <= DATE(?)"
        stats_params.append(data_fim)
    
    stats = conn.execute(stats_query, stats_params).fetchone()
    conn.close()
    
    # Criar documento PDF
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=0.5*inch, leftMargin=0.5*inch, topMargin=0.5*inch, bottomMargin=0.5*inch)
    
    elements = []
    styles = getSampleStyleSheet()
    
    # Título
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        textColor=colors.HexColor('#4CAF50'),
        spaceAfter=12,
        alignment=TA_CENTER
    )
    
    elements.append(Paragraph("NadoTech - Relatório de Feedbacks", title_style))
    elements.append(Spacer(1, 0.2*inch))
    
    # Data do relatório
    date_style = ParagraphStyle(
        'DateStyle',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.grey,
        alignment=TA_CENTER
    )
    elements.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y às %H:%M')}", date_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Filtros aplicados
    if status or data_inicio or data_fim:
        filter_text = "<b>Filtros Aplicados:</b> "
        filters = []
        if status:
            filters.append(f"Status: {status}")
        if data_inicio:
            filters.append(f"Início: {data_inicio}")
        if data_fim:
            filters.append(f"Fim: {data_fim}")
        filter_text += " | ".join(filters)
        elements.append(Paragraph(filter_text, styles['Normal']))
        elements.append(Spacer(1, 0.2*inch))
    
    # Estatísticas
    stats_data = [
        ['Total de Feedbacks', str(stats['total_feedbacks'])],
        ['Valor Total', f"R$ {stats['valor_total']:.2f}"],
        ['Concluídos', str(stats['concluidos'])],
        ['Em Andamento', str(stats['em_andamento'])]
    ]
    
    stats_table = Table(stats_data, colWidths=[3*inch, 1.5*inch])
    stats_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4CAF50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))
    elements.append(stats_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Tabela de feedbacks
    elements.append(Paragraph(f"<b>Relação de Feedbacks ({len(feedbacks)} registros)</b>", styles['Heading2']))
    elements.append(Spacer(1, 0.2*inch))
    
    # Cabeçalho da tabela
    table_data = [['ID', 'Cliente', 'Telefone', 'Serviço', 'Valor', 'Status', 'Data']]
    
    for fb in feedbacks:
        data_formatada = fb['data_registro'][:10] if fb['data_registro'] else 'N/A'
        table_data.append([
            str(fb['id']),
            fb['nome'][:25] + '...' if len(fb['nome']) > 25 else fb['nome'],
            fb['telefone'],
            fb['servico'][:30] + '...' if len(fb['servico']) > 30 else fb['servico'],
            f"R$ {fb['valor']:.2f}" if fb['valor'] else 'R$ 0.00',
            fb['status'],
            data_formatada
        ])
    
    # Criar tabela
    table = Table(table_data, colWidths=[0.5*inch, 1.5*inch, 1*inch, 2*inch, 1*inch, 1.2*inch, 1*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2196F3')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f5f5')]),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    elements.append(table)
    elements.append(Spacer(1, 0.2*inch))
    
    # Rodapé
    footer_style = ParagraphStyle(
        'FooterStyle',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.grey,
        alignment=TA_CENTER
    )
    elements.append(Paragraph("NadoTech - Sistema de Gestão", footer_style))
    elements.append(Paragraph("Relatório gerado automaticamente", footer_style))
    
    # Build PDF
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'relatorio_feedback_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf'
    )

@app.route('/feedback/lista')
@login_required
def feedback_lista():
    """Listar todos os feedbacks registrados com filtros"""
    conn = get_db()
    
    # Criar tabela se não existir (para garantir)
    conn.execute('''CREATE TABLE IF NOT EXISTS feedback_clientes
        (id INTEGER PRIMARY KEY AUTOINCREMENT,
         nome TEXT NOT NULL,
         telefone TEXT NOT NULL,
         servico TEXT NOT NULL,
         valor REAL,
         avaliacao TEXT NOT NULL,
         status TEXT NOT NULL,
         data_registro TEXT NOT NULL,
         balconista_id INTEGER NOT NULL,
         concluido_em TEXT,
         garantia_dias INTEGER DEFAULT 90)''')
    
    # Construir query com filtros
    query = """
        SELECT f.*, b.nome as balconista_nome 
        FROM feedback_clientes f
        LEFT JOIN balconistas b ON f.balconista_id = b.user_id
        WHERE 1=1
    """
    params = []
    
    # Filtro por status
    status = request.args.get('status')
    if status:
        query += " AND f.status = ?"
        params.append(status)
    
    # Filtro por data
    data_inicio = request.args.get('data_inicio')
    data_fim = request.args.get('data_fim')
    
    if data_inicio:
        query += " AND DATE(f.data_registro) >= DATE(?)"
        params.append(data_inicio)
    
    if data_fim:
        query += " AND DATE(f.data_registro) <= DATE(?)"
        params.append(data_fim)
    
    # Filtro por busca (nome ou telefone)
    busca = request.args.get('busca')
    if busca:
        query += " AND (f.nome LIKE ? OR f.telefone LIKE ?)"
        params.append(f'%{busca}%')
        params.append(f'%{busca}%')
    
    query += " ORDER BY f.data_registro DESC"
    
    # Buscar feedbacks
    feedbacks = conn.execute(query, params).fetchall()
    
    # Estatísticas
    stats = conn.execute('''
        SELECT 
            COUNT(*) as total_feedbacks,
            COALESCE(SUM(valor), 0) as valor_total,
            SUM(CASE WHEN status = 'Concluído' THEN 1 ELSE 0 END) as concluidos,
            SUM(CASE WHEN status = 'Em andamento' THEN 1 ELSE 0 END) as em_andamento
        FROM feedback_clientes
    ''').fetchone()
    
    conn.close()
    
    estatisticas = {
        'total_feedbacks': stats['total_feedbacks'],
        'valor_total': stats['valor_total'] or 0,
        'concluidos': stats['concluidos'] or 0,
        'em_andamento': stats['em_andamento'] or 0
    }
    
    return render_template('feedback_lista.html', 
                         feedbacks=feedbacks,
                         estatisticas=estatisticas)


@app.route('/feedback/editar/<int:feedback_id>', methods=['GET', 'POST'])
@login_required
def feedback_editar(feedback_id):
    """Editar um feedback existente"""
    conn = get_db()
    
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        telefone = request.form.get('telefone', '').strip()
        servico = request.form.get('servico', '').strip()
        avaliacao = request.form.get('avaliacao', '').strip()
        status = request.form.get('status', 'Concluído')
        
        try:
            valor_str = request.form.get('valor', '0').strip()
            valor_str = valor_str.replace('.', '').replace(',', '.')
            valor = float(valor_str) if valor_str else 0
        except (ValueError, TypeError):
            valor = 0
        
        try:
            garantia_dias = int(request.form.get('garantia_dias', 90))
        except (ValueError, TypeError):
            garantia_dias = 90
        
        if not nome or not telefone or not servico or not avaliacao:
            flash('Preencha todos os campos obrigatórios.', 'error')
        else:
            # Se status mudou para Concluído, registrar data de conclusão
            concluido_em = None
            if status == 'Concluído':
                concluido_em = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            conn.execute('''
                UPDATE feedback_clientes 
                SET nome = ?, telefone = ?, servico = ?, valor = ?, 
                    avaliacao = ?, status = ?, concluido_em = ?, garantia_dias = ?
                WHERE id = ?
            ''', (nome, telefone, servico, valor, avaliacao, status, concluido_em, garantia_dias, feedback_id))
            
            conn.commit()
            conn.close()
            
            flash(f'Feedback de {nome} atualizado com sucesso!', 'success')
            return redirect(url_for('feedback_lista'))
    
    # GET: buscar dados do feedback
    feedback = conn.execute(
        "SELECT * FROM feedback_clientes WHERE id = ?", 
        (feedback_id,)
    ).fetchone()
    
    conn.close()
    
    if not feedback:
        flash('Feedback não encontrado.', 'error')
        return redirect(url_for('feedback_lista'))
    
    return render_template('feedback_editar.html', feedback=feedback)


@app.route('/feedback/excluir/<int:feedback_id>')
@login_required
def feedback_excluir(feedback_id):
    """Excluir um feedback"""
    conn = get_db()
    
    # Buscar nome para mensagem
    feedback = conn.execute(
        "SELECT nome FROM feedback_clientes WHERE id = ?", 
        (feedback_id,)
    ).fetchone()
    
    if feedback:
        conn.execute("DELETE FROM feedback_clientes WHERE id = ?", (feedback_id,))
        conn.commit()
        flash(f'Feedback de {feedback["nome"]} excluído com sucesso!', 'success')
    else:
        flash('Feedback não encontrado.', 'error')
    
    conn.close()
    return redirect(url_for('feedback_lista'))


@app.route('/feedback/concluir/<int:feedback_id>')
@login_required
def feedback_concluir(feedback_id):
    """Marcar feedback como concluído"""
    conn = get_db()
    
    conn.execute('''
        UPDATE feedback_clientes 
        SET status = 'Concluído', concluido_em = ?
        WHERE id = ?
    ''', (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), feedback_id))
    
    conn.commit()
    conn.close()
    
    flash('Feedback marcado como concluído!', 'success')
    return redirect(url_for('feedback_lista'))

if __name__ == '__main__':
    init_db()
    print("🤖 O Sistema está Rodando ✅")
    print("🤖 O Sistema está Pronto pra ser usado ✅")
    print("\n📱 Acesse:")
    print("   http://localhost:5000")
    print("   http://127.0.0.1:5000\n")
    app.run(host='0.0.0.0', port=5000, debug=False)