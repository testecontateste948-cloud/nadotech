import logging
import warnings
warnings.filterwarnings("ignore")
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ConversationHandler, ContextTypes, filters
import sqlite3
from datetime import datetime, timedelta
import os
import json
import asyncio
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

# Desabilitar todos os logs do telegram e bibliotecas
logging.getLogger().setLevel(logging.ERROR)
logging.getLogger('httpx').setLevel(logging.ERROR)
logging.getLogger('telegram').setLevel(logging.ERROR)
logging.getLogger('telegram.vendor.ptb_urllib3.urllib3').setLevel(logging.ERROR)

# Estados para ConversationHandler
(NOME_CLIENTE, TELEFONE, TIPO_SERVICO, VALOR, FOTO_DISPOSITIVO, 
 NOME_PECA, QUANTIDADE_PECA, TIPO_MOV_PECA, VALOR_PECA) = range(9)

# IDs dos administradores (substitua pelo seu ID)
ADMIN_IDS = [6118963180]
TOKEN = "8567329507:AAH1PUSPZZDvMNba2iMFks4ET9q2I8niUZQ"

print("🤖 O Sistema está configurado ✅")

# Inicializar banco de dados
def init_db():
    conn = sqlite3.connect('oficina.db')
    c = conn.cursor()
    
    # Tabela de clientes
    c.execute('''CREATE TABLE IF NOT EXISTS clientes
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  nome TEXT NOT NULL,
                  telefone TEXT NOT NULL,
                  tipo_servico TEXT NOT NULL,
                  valor REAL,
                  foto_id TEXT,
                  data_registro TEXT,
                  balconista_id INTEGER)''')
    
    # Tabela de peças
    c.execute('''CREATE TABLE IF NOT EXISTS pecas
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  nome TEXT NOT NULL,
                  quantidade INTEGER NOT NULL,
                  valor REAL,
                  data_movimento TEXT,
                  tipo_movimento TEXT,
                  balconista_id INTEGER)''')
    try:
        c.execute("ALTER TABLE pecas ADD COLUMN valor REAL")
    except sqlite3.OperationalError:
        pass  # coluna já existe
    
    # Tabela de balconistas
    c.execute('''CREATE TABLE IF NOT EXISTS balconistas
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER UNIQUE NOT NULL,
                  nome TEXT NOT NULL,
                  ativo INTEGER DEFAULT 1)''')
    
    conn.commit()
    conn.close()

# Funções auxiliares
def check_balconista(user_id):
    conn = sqlite3.connect('oficina.db')
    c = conn.cursor()
    c.execute("SELECT * FROM balconistas WHERE user_id = ? AND ativo = 1", (user_id,))
    result = c.fetchone()
    conn.close()
    return result

def check_admin(user_id):
    return user_id in ADMIN_IDS

# Gerar PDF com relatório completo
def gerar_relatorio_pdf():
    conn = sqlite3.connect('oficina.db')
    c = conn.cursor()
    
    arquivo = f"relatorio_oficina_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), arquivo)
    
    doc = SimpleDocTemplate(caminho, pagesize=A4)
    story = []
    styles = getSampleStyleSheet()
    
    # Título
    story.append(Paragraph("RELATÓRIO GERAL - OFICINA NADO TECH", styles['Title']))
    story.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}", styles['Normal']))
    story.append(Spacer(1, 20))
    
    # Resumo: Faturamento, balconistas, clientes por balconista
    c.execute("SELECT COUNT(*) FROM balconistas WHERE ativo = 1")
    qtd_balconistas = c.fetchone()[0]
    c.execute("SELECT COUNT(*), COALESCE(SUM(valor), 0) FROM clientes")
    qtd_clientes, faturamento_total = c.fetchone()
    faturamento_total = faturamento_total or 0
    
    # Produtos e vendas
    c.execute("SELECT COUNT(*) FROM produtos")
    qtd_produtos = c.fetchone()[0]
    c.execute("SELECT SUM(estoque * valor_unitario) FROM produtos")
    valor_estoque_produtos = c.fetchone()[0] or 0
    c.execute("SELECT COUNT(*), COALESCE(SUM(valor_total), 0) FROM vendas")
    qtd_vendas, total_vendas = c.fetchone()
    total_vendas = total_vendas or 0
    
    story.append(Paragraph("RESUMO GERAL", styles['Heading2']))
    story.append(Paragraph(f"• Faturamento total (serviços): R$ {faturamento_total:.2f}", styles['Normal']))
    story.append(Paragraph(f"• Total de clientes: {qtd_clientes}", styles['Normal']))
    story.append(Paragraph(f"• Quantidade de balconistas: {qtd_balconistas}", styles['Normal']))
    story.append(Paragraph(f"• Produtos cadastrados: {qtd_produtos}", styles['Normal']))
    story.append(Paragraph(f"• Valor em estoque (produtos): R$ {valor_estoque_produtos:.2f}", styles['Normal']))
    story.append(Paragraph(f"• Total vendido (produtos): R$ {total_vendas:.2f} ({qtd_vendas} vendas)", styles['Normal']))
    story.append(Spacer(1, 10))
    
    c.execute('''SELECT COALESCE(b.nome, 'Admin/Outros') as nome, COUNT(c.id) as qtd_clientes, COALESCE(SUM(c.valor), 0) as faturamento
                 FROM clientes c
                 LEFT JOIN balconistas b ON b.user_id = c.balconista_id
                 GROUP BY c.balconista_id
                 ORDER BY faturamento DESC''')
    balconistas_resumo = c.fetchall()
    if balconistas_resumo:
        story.append(Paragraph("CLIENTES E FATURAMENTO POR BALCONISTA", styles['Heading2']))
        data_balc = [['Balconista', 'Clientes', 'Faturamento (R$)']]
        for nome, qtd, fat in balconistas_resumo:
            data_balc.append([str(nome), str(qtd), f"R$ {fat:.2f}"])
        tbl_balc = Table(data_balc, colWidths=[150, 80, 100])
        tbl_balc.setStyle(TableStyle([('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.black), ('GRID', (0, 0), (-1, -1), 0.25, colors.grey), ('FONTSIZE', (0, 0), (-1, -1), 8)]))
        story.append(tbl_balc)
        story.append(Spacer(1, 20))
    
    # Clientes
    c.execute('''SELECT nome, telefone, tipo_servico, valor, data_registro FROM clientes ORDER BY data_registro DESC''')
    clientes = c.fetchall()
    if clientes:
        story.append(Paragraph("CLIENTES", styles['Heading2']))
        data_cli = [['Nome', 'Telefone', 'Serviço', 'Valor (R$)', 'Data']]
        for row in clientes:
            data_cli.append([str(x) for x in row[:4]] + [str(row[4])])
        tbl = Table(data_cli, colWidths=[80, 80, 100, 60, 80])
        tbl.setStyle(TableStyle([('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey), ('BOX', (0, 0), (-1, -1), 0.5, colors.black),
            ('GRID', (0, 0), (-1, -1), 0.25, colors.grey), ('FONTSIZE', (0, 1), (-1, -1), 8)]))
        story.append(tbl)
        story.append(Spacer(1, 15))
    
    # Movimentação de peças
    c.execute('''SELECT nome, quantidade, valor, tipo_movimento, data_movimento FROM pecas ORDER BY data_movimento DESC''')
    pecas = c.fetchall()
    if pecas:
        story.append(Paragraph("MOVIMENTAÇÃO DE PEÇAS", styles['Heading2']))
        data_pec = [['Peça', 'Qtd', 'Valor (R$)', 'Tipo', 'Data']]
        for row in pecas:
            val = f"R$ {row[2]:.2f}" if row[2] is not None else "-"
            data_pec.append([str(row[0]), str(row[1]), val, str(row[3]), str(row[4])])
        tbl2 = Table(data_pec, colWidths=[120, 40, 70, 60, 90])
        tbl2.setStyle(TableStyle([('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.black), ('GRID', (0, 0), (-1, -1), 0.25, colors.grey), ('FONTSIZE', (0, 0), (-1, -1), 8)]))
        story.append(tbl2)
        story.append(Spacer(1, 15))
    
    # Produtos cadastrados
    c.execute('''SELECT nome, valor_unitario, estoque, data_cadastro FROM produtos ORDER BY nome''')
    produtos = c.fetchall()
    if produtos:
        story.append(Paragraph("PRODUTOS CADASTRADOS", styles['Heading2']))
        data_prod = [['Produto', 'Valor Unit. (R$)', 'Estoque', 'Total Estocado']]
        for row in produtos:
            total_estocado = row[1] * row[2]
            data_prod.append([str(row[0]), f"R$ {row[1]:.2f}", str(row[2]), f"R$ {total_estocado:.2f}"])
        tbl3 = Table(data_prod, colWidths=[150, 80, 60, 90])
        tbl3.setStyle(TableStyle([('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.black), ('GRID', (0, 0), (-1, -1), 0.25, colors.grey), ('FONTSIZE', (0, 0), (-1, -1), 8)]))
        story.append(tbl3)
        story.append(Spacer(1, 15))
    
    # Vendas realizadas
    c.execute('''SELECT p.nome, v.quantidade, v.valor_total, v.data_venda 
                 FROM vendas v 
                 JOIN produtos p ON v.produto_id = p.id 
                 ORDER BY v.data_venda DESC''')
    vendas = c.fetchall()
    if vendas:
        story.append(Paragraph("VENDAS REALIZADAS", styles['Heading2']))
        data_vend = [['Produto', 'Qtd', 'Total (R$)', 'Data']]
        for row in vendas:
            data_vend.append([str(row[0]), str(row[1]), f"R$ {row[2]:.2f}", str(row[3])])
        tbl4 = Table(data_vend, colWidths=[150, 50, 80, 100])
        tbl4.setStyle(TableStyle([('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.black), ('GRID', (0, 0), (-1, -1), 0.25, colors.grey), ('FONTSIZE', (0, 0), (-1, -1), 8)]))
        story.append(tbl4)
        story.append(Spacer(1, 15))
    
    conn.close()
    
    if not (clientes or pecas):
        story.append(Paragraph("Nenhum dado registrado.", styles['Normal']))
    
    doc.build(story)
    return caminho

# Excluir dados mais antigos que 30 dias
def limpar_dados_30_dias():
    conn = sqlite3.connect('oficina.db')
    c = conn.cursor()
    data_limite = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    
    c.execute("DELETE FROM clientes WHERE data_registro < ?", (data_limite,))
    c.execute("DELETE FROM pecas WHERE data_movimento < ?", (data_limite,))
    conn.commit()
    conn.close()

# Limpar TODOS os dados (clientes, peças - mantém balconistas)
def limpar_todos_dados():
    conn = sqlite3.connect('oficina.db')
    c = conn.cursor()
    c.execute("DELETE FROM clientes")
    c.execute("DELETE FROM pecas")
    conn.commit()
    conn.close()

# Handlers principais
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    nome = update.effective_user.first_name
    
    # Se veio de callback (botão Voltar), usar edit_message_text; senão reply_text
    is_callback = update.callback_query is not None
    
    if check_admin(user_id):
        keyboard = [
            [InlineKeyboardButton("👥 Cadastrar Balconista", callback_data="cad_balconista")],
            [InlineKeyboardButton("📊 Relatórios", callback_data="relatorios")],
            [InlineKeyboardButton("📝 Registrar Cliente", callback_data="reg_cliente")],
            [InlineKeyboardButton("📦 Controle de Peças", callback_data="controle_pecas")],
            [InlineKeyboardButton("🛍️ Produtos e Vendas", callback_data="produtos_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        texto = f"👋 Olá Administrador {nome}!\nBem-vindo ao sistema da oficina.\nEscolha uma opção:"
        if is_callback:
            await update.callback_query.edit_message_text(texto, reply_markup=reply_markup)
        else:
            await update.message.reply_text(texto, reply_markup=reply_markup)
    elif check_balconista(user_id):
        keyboard = [
            [InlineKeyboardButton("📝 Registrar Cliente", callback_data="reg_cliente")],
            [InlineKeyboardButton("📦 Controle de Peças", callback_data="controle_pecas")],
            [InlineKeyboardButton("🛍️ Produtos e Vendas", callback_data="produtos_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        texto = f"👋 Olá {nome}!\nBem-vindo ao sistema da oficina.\nEscolha uma opção:"
        if is_callback:
            await update.callback_query.edit_message_text(texto, reply_markup=reply_markup)
        else:
            await update.message.reply_text(texto, reply_markup=reply_markup)
    else:
        texto = "❌ Acesso negado. Você não tem permissão para usar este bot."
        if is_callback:
            await update.callback_query.edit_message_text(texto)
        else:
            await update.message.reply_text(texto)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    
    if query.data == "reg_cliente":
        if check_admin(user_id) or check_balconista(user_id):
            context.user_data['balconista_id'] = user_id
            await query.edit_message_text("📝 Digite o nome do cliente:")
            return NOME_CLIENTE
        else:
            await query.edit_message_text("❌ Acesso negado.")
            return ConversationHandler.END
    
    elif query.data == "cad_balconista":
        if check_admin(user_id):
            await query.edit_message_text(
                "👥 Para cadastrar um novo balconista, envie o ID do Telegram dele.\n"
                "Para obter o ID, o usuário deve enviar qualquer mensagem para @userinfobot"
            )
            context.user_data['aguardando_id_balconista'] = True
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "relatorios":
        if check_admin(user_id):
            keyboard = [
                [InlineKeyboardButton("📊 Clientes por período", callback_data="rel_clientes")],
                [InlineKeyboardButton("📦 Movimentação de peças", callback_data="rel_pecas")],
                [InlineKeyboardButton("💰 Faturamento", callback_data="rel_faturamento")],
                [InlineKeyboardButton("📄 Gerar Relatório PDF", callback_data="gerar_relatorio_pdf")],
                [InlineKeyboardButton("🗑️ Limpar Tudo", callback_data="limpar_tudo")],
                [InlineKeyboardButton("🔙 Voltar", callback_data="voltar_menu")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text("📊 Relatórios disponíveis:", reply_markup=reply_markup)
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "controle_pecas":
        if check_admin(user_id) or check_balconista(user_id):
            keyboard = [
                [InlineKeyboardButton("➕ Entrada de peças", callback_data="entrada_peca")],
                [InlineKeyboardButton("➖ Saída de peças", callback_data="saida_peca")],
                [InlineKeyboardButton("📋 Estoque atual", callback_data="estoque")],
                [InlineKeyboardButton("🔙 Voltar", callback_data="voltar_menu")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text("📦 Controle de Peças:", reply_markup=reply_markup)
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "produtos_menu":
        if check_admin(user_id) or check_balconista(user_id):
            keyboard = [
                [InlineKeyboardButton("📝 Cadastrar Produto", callback_data="cadastrar_produto")],
                [InlineKeyboardButton("💰 Vender Produto", callback_data="vender_produto")],
                [InlineKeyboardButton("📊 Ver Estoque", callback_data="ver_estoque_produtos")],
                [InlineKeyboardButton("🔙 Voltar", callback_data="voltar_menu")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text("🛍️ Produtos e Vendas:", reply_markup=reply_markup)
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "voltar_menu":
        await start(update, context)
    
    elif query.data == "entrada_peca" or query.data == "saida_peca":
        context.user_data['tipo_movimento'] = 'entrada' if query.data == 'entrada_peca' else 'saida'
        await query.edit_message_text("📦 Digite o nome da peça:")
        return NOME_PECA
    
    elif query.data == "estoque":
        if check_admin(user_id) or check_balconista(user_id):
            conn = sqlite3.connect('oficina.db')
            c = conn.cursor()
            c.execute('''SELECT nome, SUM(quantidade) as total 
                        FROM pecas 
                        GROUP BY nome 
                        HAVING total > 0
                        ORDER BY nome''')
            estoque = c.fetchall()
            conn.close()
            
            if estoque:
                mensagem = "📋 **ESTOQUE ATUAL**\n\n"
                for peca, qtd in estoque:
                    mensagem += f"📦 {peca}: {qtd} unidades\n"
            else:
                mensagem = "📭 Estoque vazio"
            
            keyboard = [[InlineKeyboardButton("🔙 Voltar", callback_data="controle_pecas")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text(mensagem, reply_markup=reply_markup)
    
    elif query.data == "rel_clientes":
        conn = sqlite3.connect('oficina.db')
        c = conn.cursor()
        c.execute('''SELECT nome, telefone, tipo_servico, valor, data_registro 
                    FROM clientes 
                    ORDER BY data_registro DESC 
                    LIMIT 10''')
        clientes = c.fetchall()
        conn.close()
        
        if clientes:
            mensagem = "📊 **ÚLTIMOS 10 CLIENTES**\n\n"
            for nome, tel, servico, valor, data in clientes:
                mensagem += f"📝 {nome}\n📞 {tel}\n🔧 {servico}\n💰 R$ {valor:.2f}\n📅 {data}\n{'-'*20}\n"
        else:
            mensagem = "📭 Nenhum cliente registrado"
        
        keyboard = [[InlineKeyboardButton("🔙 Voltar", callback_data="relatorios")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(mensagem, reply_markup=reply_markup)
    
    elif query.data == "rel_pecas":
        conn = sqlite3.connect('oficina.db')
        c = conn.cursor()
        c.execute('''SELECT nome, quantidade, valor, tipo_movimento, data_movimento 
                    FROM pecas 
                    ORDER BY data_movimento DESC 
                    LIMIT 10''')
        movimentos = c.fetchall()
        conn.close()
        
        if movimentos:
            mensagem = "📊 **ÚLTIMOS MOVIMENTOS**\n\n"
            for row in movimentos:
                nome, qtd, valor, tipo, data = row[0], row[1], row[2], row[3], row[4]
                seta = "➕" if tipo == 'entrada' else "➖"
                val_str = f" | R$ {valor:.2f}" if valor is not None else ""
                mensagem += f"{seta} {nome}: {abs(qtd)} ({tipo}){val_str}\n📅 {data}\n{'-'*20}\n"
        else:
            mensagem = "📭 Nenhum movimento registrado"
        
        keyboard = [[InlineKeyboardButton("🔙 Voltar", callback_data="relatorios")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(mensagem, reply_markup=reply_markup)
    
    elif query.data == "rel_faturamento":
        conn = sqlite3.connect('oficina.db')
        c = conn.cursor()
        c.execute('''SELECT SUM(valor) as total, COUNT(*) as qtd 
                    FROM clientes 
                    WHERE data_registro >= date('now', 'start of month')''')
        total, qtd = c.fetchone()
        conn.close()
        
        total = total or 0
        qtd = qtd or 0
        
        mensagem = f"💰 **FATURAMENTO DO MÊS**\n\n"
        mensagem += f"📊 Total de serviços: {qtd}\n"
        mensagem += f"💵 Valor total: R$ {total:.2f}\n"
        mensagem += f"📈 Média por serviço: R$ {(total/qtd if qtd > 0 else 0):.2f}"
        
        keyboard = [[InlineKeyboardButton("🔙 Voltar", callback_data="relatorios")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(mensagem, reply_markup=reply_markup)
    
    elif query.data == "gerar_relatorio_pdf":
        if check_admin(user_id):
            await query.edit_message_text("⏳ Gerando PDF...")
            try:
                caminho = gerar_relatorio_pdf()
                with open(caminho, 'rb') as f:
                    await context.bot.send_document(
                        chat_id=query.message.chat_id,
                        document=f,
                        filename=os.path.basename(caminho),
                        caption="📄 Relatório geral gerado com sucesso!"
                    )
                os.remove(caminho)
                keyboard = [[InlineKeyboardButton("🔙 Voltar", callback_data="relatorios")]]
                await query.edit_message_text("✅ PDF enviado!", reply_markup=InlineKeyboardMarkup(keyboard))
            except Exception as e:
                await query.edit_message_text(f"❌ Erro ao gerar PDF: {e}")
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "limpar_tudo":
        if check_admin(user_id):
            keyboard = [
                [InlineKeyboardButton("⚠️ Sim, limpar tudo", callback_data="limpar_tudo_confirmar")],
                [InlineKeyboardButton("🔙 Não, voltar", callback_data="relatorios")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text(
                "⚠️ **ATENÇÃO**\n\nTem certeza? Isso apagará TODOS os dados:\n"
                "• Clientes\n• Peças\n\nOs balconistas serão mantidos.",
                reply_markup=reply_markup
            )
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "limpar_tudo_confirmar":
        if check_admin(user_id):
            limpar_todos_dados()
            keyboard = [[InlineKeyboardButton("🔙 Voltar", callback_data="relatorios")]]
            await query.edit_message_text(
                "✅ Todos os dados foram excluídos (clientes, peças).",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "cadastrar_produto":
        if check_admin(user_id) or check_balconista(user_id):
            await query.edit_message_text("📝 **Cadastro de Produto**\n\nEnvie o nome do produto:")
            context.user_data['etapa_cadastro_produto'] = 'nome'
            return NOME_PECA  # Reutiliza estado
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "vender_produto":
        if check_admin(user_id) or check_balconista(user_id):
            await query.edit_message_text("💰 **Venda de Produto**\n\nEnvie o nome do produto:")
            context.user_data['etapa_venda_produto'] = 'nome'
            return NOME_PECA  # Reutiliza estado
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    elif query.data == "ver_estoque_produtos":
        if check_admin(user_id) or check_balconista(user_id):
            conn = sqlite3.connect('oficina.db')
            c = conn.cursor()
            c.execute('''SELECT nome, valor_unitario, estoque FROM produtos ORDER BY nome''')
            produtos = c.fetchall()
            conn.close()
            
            if produtos:
                mensagem = "📊 **ESTOQUE DE PRODUTOS**\n\n"
                for nome, valor, estoque in produtos:
                    total = valor * estoque
                    mensagem += f"🏷️ {nome}\n   💰 R$ {valor:.2f} | 📦 {estoque} un | Total: R$ {total:.2f}\n{'-'*20}\n"
            else:
                mensagem = "📭 Nenhum produto cadastrado"
            
            keyboard = [[InlineKeyboardButton("🔙 Voltar", callback_data="produtos_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text(mensagem, reply_markup=reply_markup)
        else:
            await query.edit_message_text("❌ Acesso negado.")
    
    return ConversationHandler.END

# ConversationHandler para registro de clientes
async def cliente_nome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['cliente_nome'] = update.message.text
    await update.message.reply_text("📞 Digite o telefone do cliente:")
    return TELEFONE

async def cliente_telefone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['cliente_telefone'] = update.message.text
    await update.message.reply_text("🔧 Digite o tipo de serviço (ex: Troca de tela, Formatação, etc):")
    return TIPO_SERVICO

async def cliente_servico(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['cliente_servico'] = update.message.text
    await update.message.reply_text("💰 Digite o valor do serviço (apenas números):")
    return VALOR

async def cliente_valor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        valor = float(update.message.text)
        context.user_data['cliente_valor'] = valor
        await update.message.reply_text("📸 Envie uma foto do dispositivo (ou digite 'pular' para continuar sem foto):")
        return FOTO_DISPOSITIVO
    except ValueError:
        await update.message.reply_text("❌ Valor inválido. Digite apenas números (ex: 150.00):")
        return VALOR

async def cliente_foto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text and update.message.text.lower() == 'pular':
        foto_id = None
    elif update.message.photo:
        foto_id = update.message.photo[-1].file_id
    else:
        await update.message.reply_text("❌ Por favor, envie uma foto ou digite 'pular':")
        return FOTO_DISPOSITIVO
    
    # Validar se todos os dados estão presentes
    if not all([context.user_data.get('cliente_nome'), 
                context.user_data.get('cliente_telefone'),
                context.user_data.get('cliente_servico'),
                context.user_data.get('cliente_valor')]):
        await update.message.reply_text("❌ Erro: Dados incompletos. Por favor, reinicie o registro com /start")
        context.user_data.clear()
        return ConversationHandler.END
    
    # Salvar no banco de dados
    conn = sqlite3.connect('oficina.db')
    c = conn.cursor()
    c.execute('''INSERT INTO clientes 
                 (nome, telefone, tipo_servico, valor, foto_id, data_registro, balconista_id)
                 VALUES (?, ?, ?, ?, ?, ?, ?)''',
              (context.user_data['cliente_nome'],
               context.user_data['cliente_telefone'],
               context.user_data['cliente_servico'],
               context.user_data['cliente_valor'],
               foto_id,
               datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
               context.user_data.get('balconista_id', update.effective_user.id)))
    conn.commit()
    conn.close()
    
    
    await update.message.reply_text(
        f"✅ Cliente registrado com sucesso!\n\n"
        f"📝 Nome: {context.user_data['cliente_nome']}\n"
        f"📞 Telefone: {context.user_data['cliente_telefone']}\n"
        f"🔧 Serviço: {context.user_data['cliente_servico']}\n"
        f"💰 Valor: R$ {context.user_data['cliente_valor']:.2f}"
    )
    
    # Limpar dados
    context.user_data.clear()
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Operação cancelada.")
    context.user_data.clear()
    return ConversationHandler.END

# Handler separado para navegação do menu (não entra nos conversation handlers)
async def menu_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    
    # Se estiver em um conversation handler, não processa aqui
    if context.user_data.get('aguardando_id_balconista'):
        return ConversationHandler.END
    
    # Processa apenas botões de menu
    if query.data in ["cad_balconista", "relatorios", "controle_pecas", "voltar_menu", 
                      "rel_clientes", "rel_pecas", "rel_faturamento",
                      "estoque", "gerar_relatorio_pdf", "limpar_tudo", "limpar_tudo_confirmar",
                      "produtos_menu", "cadastrar_produto", "vender_produto", "ver_estoque_produtos"]:
        # Reutiliza o button_handler existente para estes casos
        return await button_handler(update, context)
    
    return ConversationHandler.END

# Handlers para peças
async def peca_nome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Verifica se é para cadastro/venda de produtos
    if context.user_data.get('etapa_cadastro_produto') or context.user_data.get('etapa_venda_produto'):
        context.user_data['produto_nome'] = update.message.text
        
        if context.user_data.get('etapa_cadastro_produto'):
            await update.message.reply_text("💰 Digite o valor unitário do produto (R$):")
            return VALOR_PECA  # Reutiliza estado para valor
        elif context.user_data.get('etapa_venda_produto'):
            await update.message.reply_text("🔢 Digite a quantidade para venda:")
            return QUANTIDADE_PECA  # Reutiliza estado para quantidade
    
    # Fluxo normal de peças
    context.user_data['peca_nome'] = update.message.text
    await update.message.reply_text("🔢 Digite a quantidade:")
    return QUANTIDADE_PECA

async def peca_quantidade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Verifica se é para venda de produtos
    if context.user_data.get('etapa_venda_produto'):
        try:
            quantidade = int(update.message.text)
            if quantidade <= 0:
                await update.message.reply_text("❌ Quantidade deve ser maior que zero. Digite novamente:")
                return QUANTIDADE_PECA
            
            # Verificar estoque do produto
            conn = sqlite3.connect('oficina.db')
            c = conn.cursor()
            c.execute("SELECT id, valor_unitario, estoque FROM produtos WHERE nome = ?", 
                     (context.user_data['produto_nome'],))
            produto = c.fetchone()
            
            if not produto:
                await update.message.reply_text(f"❌ Produto não encontrado: {context.user_data['produto_nome']}")
                context.user_data.clear()
                return ConversationHandler.END
            
            produto_id, valor_unitario, estoque = produto
            
            if estoque < quantidade:
                await update.message.reply_text(f"❌ Estoque insuficiente! Disponível: {estoque}")
                context.user_data.clear()
                return ConversationHandler.END
            
            # Registrar venda
            valor_total = valor_unitario * quantidade
            c.execute('''INSERT INTO vendas 
                         (produto_id, quantidade, valor_total, data_venda, balconista_id)
                         VALUES (?, ?, ?, ?, ?)''',
                      (produto_id, quantidade, valor_total,
                       datetime.now().strftime("%Y-%m-%d %H:%M:%S"), update.effective_user.id))
            
            # Atualizar estoque
            c.execute("UPDATE produtos SET estoque = estoque - ? WHERE id = ?", (quantidade, produto_id))
            conn.commit()
            conn.close()
            
            await update.message.reply_text(
                f"✅ Venda registrada!\n"
                f"🏷️ Produto: {context.user_data['produto_nome']}\n"
                f"📊 Quantidade: {quantidade}\n"
                f"💰 Total: R$ {valor_total:.2f}"
            )
            context.user_data.clear()
            return ConversationHandler.END
            
        except ValueError:
            await update.message.reply_text("❌ Quantidade inválida. Digite apenas números:")
            return QUANTIDADE_PECA
    
    # Fluxo normal de peças
    try:
        quantidade = int(update.message.text)
        if quantidade <= 0:
            await update.message.reply_text("❌ Quantidade deve ser maior que zero. Digite novamente:")
            return QUANTIDADE_PECA
        
        context.user_data['peca_quantidade'] = quantidade
        tipo = context.user_data['tipo_movimento']
        
        # Entrada: pedir valor
        if tipo == 'entrada':
            await update.message.reply_text("💰 Digite o valor total (R$):")
            return VALOR_PECA
        
        # Saída: verificar estoque e registrar
        conn = sqlite3.connect('oficina.db')
        c = conn.cursor()
        c.execute("SELECT SUM(quantidade) FROM pecas WHERE nome = ?", 
                 (context.user_data['peca_nome'],))
        estoque = c.fetchone()[0] or 0
        conn.close()
        
        if estoque < quantidade:
            await update.message.reply_text(f"❌ Estoque insuficiente! Disponível: {estoque}")
            context.user_data.clear()
            return ConversationHandler.END
        
        conn = sqlite3.connect('oficina.db')
        c = conn.cursor()
        c.execute('''INSERT INTO pecas 
                     (nome, quantidade, valor, data_movimento, tipo_movimento, balconista_id)
                     VALUES (?, ?, ?, ?, ?, ?)''',
                  (context.user_data['peca_nome'], -quantidade, None,
                   datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                   'saida', update.effective_user.id))
        conn.commit()
        conn.close()
        
        conn = sqlite3.connect('oficina.db')
        c = conn.cursor()
        c.execute("SELECT SUM(quantidade) FROM pecas WHERE nome = ?", 
                 (context.user_data['peca_nome'],))
        estoque_atual = c.fetchone()[0] or 0
        conn.close()
        
        await update.message.reply_text(
            f"✅ Saída registrada!\n"
            f"📦 Peça: {context.user_data['peca_nome']}\n"
            f"📊 Quantidade: {quantidade}\n"
            f"📈 Estoque atual: {estoque_atual}"
        )
        context.user_data.clear()
        return ConversationHandler.END
        
    except ValueError:
        await update.message.reply_text("❌ Quantidade inválida. Digite apenas números:")
        return QUANTIDADE_PECA


async def peca_valor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler para valor na entrada de peças ou cadastro de produtos."""
    
    # Verifica se é para cadastro de produtos
    if context.user_data.get('etapa_cadastro_produto'):
        try:
            valor = float(update.message.text.replace(',', '.'))
            if valor < 0:
                await update.message.reply_text("❌ Valor inválido. Digite um número positivo:")
                return VALOR_PECA
        except (ValueError, AttributeError):
            await update.message.reply_text("❌ Valor inválido. Digite apenas números (ex: 50.00):")
            return VALOR_PECA
        
        nome = context.user_data['produto_nome']
        
        conn = sqlite3.connect('oficina.db')
        c = conn.cursor()
        try:
            c.execute('''INSERT INTO produtos 
                         (nome, valor_unitario, estoque, data_cadastro, balconista_id)
                         VALUES (?, ?, ?, ?, ?)''',
                      (nome, valor, 0,
                       datetime.now().strftime("%Y-%m-%d %H:%M:%S"), update.effective_user.id))
            conn.commit()
            conn.close()
            
            await update.message.reply_text(
                f"✅ Produto cadastrado!\n"
                f"🏷️ Nome: {nome}\n"
                f"💰 Valor unitário: R$ {valor:.2f}"
            )
        except sqlite3.IntegrityError:
            conn.close()
            await update.message.reply_text(f"❌ Produto já cadastrado: {nome}")
        
        context.user_data.clear()
        return ConversationHandler.END
    
    # Fluxo normal de entrada de peças
    try:
        valor = float(update.message.text.replace(',', '.'))
        if valor < 0:
            await update.message.reply_text("❌ Valor inválido. Digite um número positivo:")
            return VALOR_PECA
    except (ValueError, AttributeError):
        await update.message.reply_text("❌ Valor inválido. Digite apenas números (ex: 50.00):")
        return VALOR_PECA
    
    nome = context.user_data['peca_nome']
    quantidade = context.user_data['peca_quantidade']
    
    conn = sqlite3.connect('oficina.db')
    c = conn.cursor()
    c.execute('''INSERT INTO pecas 
                 (nome, quantidade, valor, data_movimento, tipo_movimento, balconista_id)
                 VALUES (?, ?, ?, ?, ?, ?)''',
              (nome, quantidade, valor,
               datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
               'entrada', update.effective_user.id))
    conn.commit()
    conn.close()
    
    conn = sqlite3.connect('oficina.db')
    c = conn.cursor()
    c.execute("SELECT SUM(quantidade) FROM pecas WHERE nome = ?", (nome,))
    estoque_atual = c.fetchone()[0] or 0
    conn.close()
    
    await update.message.reply_text(
        f"✅ Entrada registrada!\n"
        f"📦 Peça: {nome}\n"
        f"📊 Quantidade: {quantidade}\n"
        f"💰 Valor: R$ {valor:.2f}\n"
        f"📈 Estoque atual: {estoque_atual}"
    )
    context.user_data.clear()
    return ConversationHandler.END

# Handler para mensagens de texto
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if context.user_data.get('aguardando_id_balconista'):
        if check_admin(user_id):
            try:
                novo_balconista_id = int(update.message.text)
                nome_balconista = update.message.text
                
                conn = sqlite3.connect('oficina.db')
                c = conn.cursor()
                c.execute("INSERT OR IGNORE INTO balconistas (user_id, nome) VALUES (?, ?)",
                         (novo_balconista_id, nome_balconista))
                conn.commit()
                conn.close()
                
                await update.message.reply_text(f"✅ Balconista {nome_balconista} cadastrado com sucesso!")
                
                context.user_data['aguardando_id_balconista'] = False
                
            except ValueError:
                await update.message.reply_text("❌ ID inválido. Digite apenas números.")
        else:
            await update.message.reply_text("❌ Acesso negado.")
            context.user_data['aguardando_id_balconista'] = False


# Função principal
def main():
    # Inicializar banco de dados
    init_db()
    
    # Criar event loop para Python 3.14+
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    
    # job_queue desativado por incompatibilidade com Python 3.14
    application = Application.builder().token(TOKEN).job_queue(None).build()
    
    # ConversationHandler para registro de clientes
    cliente_conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(button_handler, pattern="^reg_cliente$")],
        states={
            NOME_CLIENTE: [MessageHandler(filters.TEXT & ~filters.COMMAND, cliente_nome)],
            TELEFONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, cliente_telefone)],
            TIPO_SERVICO: [MessageHandler(filters.TEXT & ~filters.COMMAND, cliente_servico)],
            VALOR: [MessageHandler(filters.TEXT & ~filters.COMMAND, cliente_valor)],
            FOTO_DISPOSITIVO: [MessageHandler(filters.PHOTO | filters.TEXT, cliente_foto)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        per_message=False  # Deve ser False: callback e mensagem de texto são msg diferentes
    )
    
    # ConversationHandler para controle de peças
    peca_conv_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(button_handler, pattern="^entrada_peca$"),
            CallbackQueryHandler(button_handler, pattern="^saida_peca$")
        ],
        states={
            NOME_PECA: [MessageHandler(filters.TEXT & ~filters.COMMAND, peca_nome)],
            QUANTIDADE_PECA: [MessageHandler(filters.TEXT & ~filters.COMMAND, peca_quantidade)],
            VALOR_PECA: [MessageHandler(filters.TEXT & ~filters.COMMAND, peca_valor)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        per_message=False  # Deve ser False: callback e mensagem de texto são msg diferentes
    )
    
    # Padrão para botões de menu (prioridade maior que ConversationHandlers)
    MENU_PATTERN = "^(cad_balconista|relatorios|controle_pecas|voltar_menu|rel_clientes|rel_pecas|rel_faturamento|estoque|gerar_relatorio_pdf|limpar_tudo|limpar_tudo_confirmar|produtos_menu|cadastrar_produto|vender_produto|ver_estoque_produtos)$"
    
    # Adicionar handlers
    application.add_handler(CommandHandler('start', start))
    application.add_handler(CommandHandler('cancel', cancel))
    # Menu primeiro (group=-1) para cad_balconista, relatorios, controle_pecas etc.
    application.add_handler(CallbackQueryHandler(menu_button_handler, pattern=MENU_PATTERN), group=-1)
    application.add_handler(cliente_conv_handler)
    application.add_handler(peca_conv_handler)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Limpar dados com mais de 30 dias ao iniciar (job_queue incompatível com Python 3.14)
    limpar_dados_30_dias()
    
    print("🤖 O Sistema está Rodando ✅")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()