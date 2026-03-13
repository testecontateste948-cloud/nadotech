# migrar_banco.py
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'oficina.db')

def migrar_banco():
    """Adiciona novas colunas às tabelas do sistema"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # ===== MIGRAÇÃO DA TABELA CLIENTES =====
    c.execute("PRAGMA table_info(clientes)")
    colunas_existentes = [coluna[1] for coluna in c.fetchall()]
    
    print("📋 Colunas existentes em clientes:", colunas_existentes)
    
    # Adicionar coluna observacoes se não existir
    if 'observacoes' not in colunas_existentes:
        try:
            c.execute("ALTER TABLE clientes ADD COLUMN observacoes TEXT")
            print("✅ Coluna 'observacoes' adicionada com sucesso!")
        except sqlite3.OperationalError as e:
            print(f"❌ Erro ao adicionar 'observacoes': {e}")
    else:
        print("⏩ Coluna 'observacoes' já existe")
    
    # Adicionar coluna data_entrega se não existir
    if 'data_entrega' not in colunas_existentes:
        try:
            c.execute("ALTER TABLE clientes ADD COLUMN data_entrega TEXT")
            print("✅ Coluna 'data_entrega' adicionada com sucesso!")
        except sqlite3.OperationalError as e:
            print(f"❌ Erro ao adicionar 'data_entrega': {e}")
    else:
        print("⏩ Coluna 'data_entrega' já existe")
    
    # ===== MIGRAÇÃO DA TABELA FEEDBACK_CLIENTES =====
    c.execute("PRAGMA table_info(feedback_clientes)")
    feedback_colunas = [coluna[1] for coluna in c.fetchall()]
    
    print("\n📋 Colunas existentes em feedback_clientes:", feedback_colunas)
    
    # Adicionar coluna garantia_dias se não existir
    if 'garantia_dias' not in feedback_colunas:
        try:
            c.execute("ALTER TABLE feedback_clientes ADD COLUMN garantia_dias INTEGER DEFAULT 90")
            print("✅ Coluna 'garantia_dias' adicionada com sucesso! (Padrão: 90 dias)")
        except sqlite3.OperationalError as e:
            print(f"❌ Erro ao adicionar 'garantia_dias': {e}")
    else:
        print("⏩ Coluna 'garantia_dias' já existe")
    
    conn.commit()
    conn.close()
    
    # Verificar resultado final - Clientes
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("PRAGMA table_info(clientes)")
    colunas_finais = [coluna[1] for coluna in c.fetchall()]
    conn.close()
    
    print("\n📋 Colunas finais em clientes:", colunas_finais)
    
    # Verificar resultado final - Feedback
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("PRAGMA table_info(feedback_clientes)")
    feedback_finais = [coluna[1] for coluna in c.fetchall()]
    conn.close()
    
    print("📋 Colunas finais em feedback_clientes:", feedback_finais)

if __name__ == "__main__":
    print("🔄 Iniciando migração do banco de dados...")
    migrar_banco()
    print("\n✨ Migração concluída!")