import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

mysql_uri = os.getenv('MYSQL_URI', 'mysql+pymysql://root:123456@localhost:3306/audio_collector?charset=utf8mb4')

# Parse URI somewhat naively for this specific format
# mysql+pymysql://user:pass@host:port/dbname?charset=X
try:
    auth_part = mysql_uri.split('://')[1].split('/')[0]
    user_pass, host_port = auth_part.split('@')
    user = user_pass.split(':')[0]
    password = user_pass.split(':')[1] if ':' in user_pass else ''
    host = host_port.split(':')[0]
    port = int(host_port.split(':')[1]) if ':' in host_port else 3306
    
    # Extract DB name
    db_name = mysql_uri.split('/')[3].split('?')[0]

    print(f"尝试连接 MySQL: {host}:{port} ({user})")
    conn = pymysql.connect(host=host, port=port, user=user, password=password)
    cursor = conn.cursor()
    
    print(f"尝试创建数据库: {db_name}")
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
    print(f"数据库 {db_name} 创建成功或已存在！")
    
    cursor.close()
    conn.close()
except Exception as e:
    print(f"创建数据库失败: {e}")
    print("\n你需要手动登录 MySQL 并执行：\nCREATE DATABASE IF NOT EXISTS audio_collector CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
