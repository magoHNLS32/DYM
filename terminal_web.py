# terminal_web.py
from flask import Flask, render_template, request, redirect, url_for, jsonify
import sqlite3
import os
import subprocess
from werkzeug.utils import secure_filename
from datetime import datetime
import usb.core
import usb.util
import time
from num2words import num2words

# -----------------------------
# Configuración de la impresora
VENDOR_ID = 0x4b43
PRODUCT_ID = 0x3538

# --- Configuración ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "inventario.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "images")
TICKETS_FOLDER = os.path.join(BASE_DIR, "tickets")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(TICKETS_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# --- Funciones de impresión mejoradas para tu impresora ---
def conectar_impresora():
    """Conecta con tu impresora específica"""
    try:
        # Buscar la impresora por sus IDs
        dev = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID)
        
        if dev is None:
            raise ValueError("Impresora no encontrada. Verifica la conexión.")
        
        # Detach kernel driver si está activo
        if dev.is_kernel_driver_active(0):
            try:
                dev.detach_kernel_driver(0)
            except usb.core.USBError as e:
                # Manejar el caso si no se puede desvincular el driver
                pass
        
        # Configurar dispositivo
        dev.set_configuration()
        
        # Obtener endpoint de salida
        cfg = dev.get_active_configuration()
        intf = cfg[(0, 0)]
        
        ep_out = usb.util.find_descriptor(
            intf,
            custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
        )
        
        if ep_out is None:
            raise ValueError("No se pudo encontrar el endpoint de salida")
        
        # Pequeña pausa para asegurar la inicialización
        time.sleep(0.5)
        return dev, ep_out
        
    except Exception as e:
        print(f"Error conectando con la impresora: {e}")
        return None, None

def imprimir_linea(ep_out, texto, negrita=False, grande=False, alinear_centro=False):
    """Envía una línea de texto a la impresora con formato"""
    try:
        # Comandos de inicialización
        if alinear_centro:
            ep_out.write(b'\x1B\x61\x01')  # Alinear al centro
        else:
            ep_out.write(b'\x1B\x61\x00')  # Alinear a la izquierda
        
        # Configurar estilo de texto
        if grande:
            ep_out.write(b'\x1B\x21\x30')  # Texto grande (doble altura y ancho)
        elif negrita:
            ep_out.write(b'\x1B\x21\x08')  # Texto en negrita
        else:
            ep_out.write(b'\x1B\x21\x00')  # Texto normal
        
        # Enviar texto
        ep_out.write(texto.encode('utf-8'))
        ep_out.write(b'\n')  # Salto de línea
        
        # Restaurar configuración por defecto
        ep_out.write(b'\x1B\x21\x00')  # Texto normal
        ep_out.write(b'\x1B\x61\x00')  # Alinear a la izquierda
        
        time.sleep(0.05)  # Pequeña pausa entre líneas
        
    except Exception as e:
        print(f"Error imprimiendo línea: {e}")

def imprimir_ticket(vendidos, total):
    """Imprime un ticket de venta completo"""
    print("DEBUG vendidos:", vendidos)
    
    dev, ep_out = conectar_impresora()
    
    if ep_out is None:
        print("No se pudo conectar a la impresora, usando método alternativo")
        return imprimir_ticket_alternativo(vendidos, total)
    
    try:
        # Inicializar impresora
        ep_out.write(b'\x1B\x40')  # Comando de inicialización
        time.sleep(0.5)
        
        # Encabezado del ticket
        imprimir_linea(ep_out, "TICKET DE VENTA", grande=True, alinear_centro=True)
        imprimir_linea(ep_out, "------------------------------", alinear_centro=True)
        imprimir_linea(ep_out, datetime.now().strftime("%d/%m/%Y %H:%M:%S"), alinear_centro=True)
        imprimir_linea(ep_out, " ")
        
        # Encabezado de columnas
        imprimir_linea(ep_out, "DESCRIPCION      CANT  TOTAL", negrita=True)
        imprimir_linea(ep_out, "------------------------------")
        
        # Items de productos
        for item in vendidos:
            # Formatear la línea para que se vea ordenada
            descripcion = item['nombre'][:16].ljust(16)
            cantidad = str(item['cantidad']).rjust(3)
            total_item = f"${item['total']:.2f}".rjust(7)
            linea = f"{descripcion} {cantidad} {total_item}"
            imprimir_linea(ep_out, linea)
        
        # Totales
        imprimir_linea(ep_out, "------------------------------")
        imprimir_linea(ep_out, f"TOTAL: ${total:.2f}", grande=True, alinear_centro=True)
        
        # Calcular e imprimir el total de artículos
        total_articulos = sum(item['cantidad'] for item in vendidos)
        imprimir_linea(ep_out, f"# Articulo(s): {total_articulos}", negrita=True)
        
        # Cantidad en letras
        imprimir_linea(ep_out, "Cantidad en letra:", negrita=True)
        total_en_letras = num2words(total, lang="es")
        total_en_letras = '(' + total_en_letras + ')'
        imprimir_linea(ep_out, total_en_letras, negrita=True)
        
        # Pie de ticket
        imprimir_linea(ep_out, " ")
        imprimir_linea(ep_out, "Gracias por su compra!", negrita=True, alinear_centro=True)
        
        # Avanzar papel y cortar
        ep_out.write(b'\n\n\n')  # Avanzar papel
        ep_out.write(b'\x1D\x56\x00')  # Cortar papel
        
        print("Ticket impreso exitosamente!")
        return {"ok": True}
        
    except Exception as e:
        print(f"Error durante la impresión: {e}")
        # Fallback al método alternativo
        return imprimir_ticket_alternativo(vendidos, total)
    finally:
        # Liberar recursos
        if dev:
            usb.util.dispose_resources(dev)

def imprimir_ticket_alternativo(vendidos, total):
    """Método alternativo de impresión por si falla la conexión directa"""
    print("Usando método alternativo de impresión...")
    
    # Crear nombre de archivo único
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = os.path.join(TICKETS_FOLDER, f"ticket_{timestamp}.txt")
    
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            # Escribir encabezado
            f.write(" " * 10 + "TICKET DE VENTA" + "\n")
            f.write("=" * 40 + "\n")
            f.write("DESCRIPCION          CANT. IMPORTE" + "\n")
            f.write("=" * 40 + "\n")
            
            # Detalle de productos
            for item in vendidos:
                descripcion = item['nombre'][:20].ljust(20)
                cantidad = f"x{item['cantidad']}".rjust(5)
                importe = f"${item['total']:.2f}".rjust(9)
                linea = f"{descripcion}{cantidad}{importe}"
                f.write(linea + "\n")
            
            f.write("=" * 40 + "\n")
            f.write(" " * 20 + f"TOTAL: ${total:.2f}" + "\n\n")
            
            # Calcular e imprimir el total de artículos
            total_articulos = sum(item['cantidad'] for item in vendidos)
            f.write(f"Artículo(s): {total_articulos}" + "\n")
            
            f.write("Cantidad en letra:" + "\n")
            total_en_letras = num2words(total, lang="es")
            total_en_letras = '(' + total_en_letras + ')'
            f.write(total_en_letras + "\n\n")
            
            f.write("Gracias por su compra!" + "\n")
            f.write("\n" * 3)  # Espacios para corte
            
        # Intentar imprimir el archivo
        imprimir_archivo(filename)
        
        return {"ok": True, "archivo": filename}
        
    except Exception as e:
        return {"ok": False, "error": str(e)}

def imprimir_archivo(archivo):
    """
    Intenta imprimir el archivo usando el comando del sistema operativo
    """
    try:
        # Para Windows
        if os.name == 'nt':
            # Asegúrate de que la impresora por defecto esté configurada
            subprocess.run(['notepad', '/p', archivo], check=True)
        # Para Linux/macOS
        else:
            # Usando lpr (asegúrate de tenerlo instalado)
            subprocess.run(['lpr', archivo], check=True)
        return True
    except Exception as e:
        print(f"Error al imprimir: {e}")
        # Si falla la impresión, al menos tenemos el archivo
        return False

def imprimir_etiqueta_code39(codigo_producto, nombre_producto):
    """
    Función que imprime la etiqueta con el nombre y el código de barras CODE39.
    """
    try:
        dev, ep_out = conectar_impresora()
        
        if ep_out is None:
            return {"ok": False, "error": "No se pudo conectar a la impresora"}
        
        # Configurar la alineación al centro
        ep_out.write(b'\x1b\x61\x01')

        # Imprimir el nombre del producto
        ep_out.write(nombre_producto.encode('utf-8'))
        ep_out.write(b"\n") # Salto de línea

        # Configurar el código de barras CODE39 (tipo=4)
        # Altura del código de barras
        ep_out.write(b"\x1D\x68\x50")
        # Ancho del código de barras
        ep_out.write(b"\x1D\x77\x02")
        # Posición del texto (abajo del código)
        ep_out.write(b"\x1D\x48\x02")

        # Comando para imprimir el código de barras
        ep_out.write(b"\x1D\x6B\x04") # \x04 para CODE39
        ep_out.write(codigo_producto.encode("utf-8") + b"\x00") # Null-terminated

        # Salto de línea para separar etiquetas
        ep_out.write(b"\n\n\n")
        # Corte de papel
        ep_out.write(b"\x1D\x56\x00")

        # Liberar recursos
        usb.util.dispose_resources(dev)
        time.sleep(1) # Pequeña pausa para que la impresora termine
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}

# --- Helpers DB ---
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def crear_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT UNIQUE,
            nombre TEXT,
            precio REAL,
            stock INTEGER,
            imagen TEXT
        );
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS ventas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            producto_id INTEGER,
            cantidad INTEGER,
            precio_unitario REAL,
            total REAL,
            fecha TEXT DEFAULT (datetime('now','localtime')),
            FOREIGN KEY(producto_id) REFERENCES productos(id)
        );
    """)
    conn.commit()
    conn.close()

def obtener_productos():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, codigo, nombre, precio, stock, imagen FROM productos ORDER BY nombre;")
    rows = c.fetchall()
    conn.close()
    return rows

def agregar_o_actualizar_producto(codigo, nombre, precio, stock, imagen_filename):
    conn = get_conn()
    c = conn.cursor()
    # Si existe por código, actualiza; si no, inserta
    c.execute("SELECT id FROM productos WHERE codigo = ?", (codigo,))
    row = c.fetchone()
    if row:
        if imagen_filename:
            c.execute("""UPDATE productos 
                            SET nombre=?, precio=?, stock=?, imagen=?
                            WHERE codigo=?""",
                        (nombre, precio, stock, imagen_filename, codigo))
        else:
            c.execute("""UPDATE productos 
                            SET nombre=?, precio=?, stock=?
                            WHERE codigo=?""",
                        (nombre, precio, stock, codigo))
    else:
        c.execute("""INSERT INTO productos (codigo, nombre, precio, stock, imagen)
                        VALUES (?, ?, ?, ?, ?)""",
                    (codigo, nombre, precio, stock, imagen_filename or ""))
    conn.commit()
    conn.close()

def registrar_venta_y_descontar(items):
    """
    items: lista de dicts [{codigo: str, cantidad: int}]
    Devuelve: dict con resumen y lista de errores si faltó stock.
    """
    conn = get_conn()
    c = conn.cursor()
    errores = []
    total_general = 0.0
    vendidos = []

    try:
        for it in items:
            codigo = it.get("codigo")
            cantidad = int(it.get("cantidad", 1))
            if cantidad <= 0:
                continue

            c.execute("SELECT id, nombre, precio, stock FROM productos WHERE codigo = ?", (codigo,))
            prod = c.fetchone()
            if not prod:
                errores.append(f"Código no encontrado: {codigo}")
                continue
            if prod["stock"] < cantidad:
                errores.append(f"Stock insuficiente para {prod['nombre']} (disp: {prod['stock']}, solicitado: {cantidad})")
                continue

            nuevo_stock = prod["stock"] - cantidad
            total = prod["precio"] * cantidad
            total_general += total

            # Insertar venta
            c.execute("""INSERT INTO ventas (producto_id, cantidad, precio_unitario, total)
                            VALUES (?, ?, ?, ?)""",
                        (prod["id"], cantidad, prod["precio"], total))
            # Descontar stock
            c.execute("UPDATE productos SET stock=? WHERE id=?", (nuevo_stock, prod["id"]))

            vendidos.append({
                "codigo": codigo,
                "nombre": prod["nombre"],
                "cantidad": cantidad,
                "precio_unitario": prod["precio"],
                "total": total
            })

        conn.commit()

        # -----------------------------
        # Imprimir ticket después de registrar venta
        if vendidos:
            try:
                resultado = imprimir_ticket(vendidos, total_general)
                if not resultado["ok"]:
                    errores.append(f"Error al imprimir ticket: {resultado.get('error', 'Error desconocido')}")
            except Exception as e:
                # No interrumpir el flujo de ventas si falla la impresora
                errores.append(f"Error al imprimir ticket: {str(e)}")

    except Exception as e:
        conn.rollback()
        return {"ok": False, "error": str(e), "errores": errores}
    finally:
        conn.close()

    return {"ok": True, "total": total_general, "vendidos": vendidos, "errores": errores}

# --- Rutas HTML ---
@app.route("/")
def index():
    productos = obtener_productos()
    return render_template("index.html", productos=productos)

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        codigo = request.form["codigo"].strip()
        nombre = request.form["nombre"].strip()
        precio = float(request.form["precio"])
        stock = int(request.form["stock"])
        imagen_file = request.files.get("imagen")
        filename = None
        if imagen_file and imagen_file.filename:
            safe = secure_filename(imagen_file.filename)
            # Evitar colisiones: prefija timestamp
            name, ext = os.path.splitext(safe)
            filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{name}{ext}"
            imagen_file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        agregar_o_actualizar_producto(codigo, nombre, precio, stock, filename)
        return redirect(url_for("admin"))

    productos = obtener_productos()
    return render_template("admin.html", productos=productos)

@app.route("/reportes")
def reportes():
    return render_template("reportes.html")

# --- APIs JSON ---
@app.route("/api/productos")
def api_productos():
    rows = obtener_productos()
    data = []
    for r in rows:
        data.append({
            "id": r["id"],
            "codigo": r["codigo"],
            "nombre": r["nombre"],
            "precio": r["precio"],
            "stock": r["stock"],
            "imagen_url": url_for('static', filename=f"images/{r['imagen']}") if r["imagen"] else url_for('static', filename="images/placeholder.png")
        })
    return jsonify(data)

@app.route("/api/buscar")
def api_buscar():
    term = (request.args.get("term") or "").strip().lower()
    if not term:
        return jsonify([])
    rows = obtener_productos()
    print(term)
    # Coincidencia por nombre o código (contiene)
    hallados = []
    for r in rows:
        if term in (r["nombre"] or "").lower() or term in (r["codigo"] or "").lower():
            hallados.append({
                "id": r["id"],
                "codigo": r["codigo"],
                "nombre": r["nombre"],
                "precio": r["precio"],
                "stock": r["stock"],
                "imagen_url": url_for('static', filename=f"images/{r['imagen']}") if r["imagen"] else url_for('static', filename="images/placeholder.png")
            })
    return jsonify(hallados)

# --- Rutas para la gestión de etiquetas ---
@app.route('/etiquetas')
def etiquetas():
    """
    Muestra la lista de productos y la interfaz para imprimir etiquetas.
    """
    productos = obtener_productos()
    return render_template('etiquetas.html', productos=productos)

@app.route('/api/imprimir_etiquetas', methods=['POST'])
def api_imprimir_etiquetas():
    """
    Recibe los datos del formularia y envía la tarea a la impresora.
    """
    data = request.get_json()
    productos_a_imprimir = data.get('productos')

    if not productos_a_imprimir:
        return jsonify({'status': 'error', 'message': 'No se seleccionó ningún producto.'}), 400

    errores = []
    try:
        for p in productos_a_imprimir:
            codigo = p.get('codigo')
            nombre = p.get('nombre')
            cantidad = int(p.get('cantidad', 1))

            for _ in range(cantidad):
                res = imprimir_etiqueta_code39(codigo, nombre)
                if not res["ok"]:
                    errores.append(f"Error al imprimir la etiqueta de {nombre}: {res['error']}")
        
        if errores:
            return jsonify({'status': 'warning', 'message': 'Etiquetas enviadas, pero con errores:', 'errores': errores}), 200
        
        return jsonify({'status': 'success', 'message': 'Etiquetas enviadas a la impresora correctamente.'}), 200

    except Exception as e:
        return jsonify({'status': 'error', 'message': f'Ocurrió un error inesperado: {e}'}), 500

@app.route("/api/venta", methods=["POST"])
def api_venta():
    data = request.get_json(silent=True) or {}
    print("DEBUG recibido en /api/venta:", data)
    items = data.get("items", [])
    res = registrar_venta_y_descontar(items)
    return jsonify(res)

@app.route("/api/reportes")
def api_reportes():
    """
    ?dia=YYYY-MM-DD  (opcional, por defecto hoy localtime)
    Devuelve: total_dia, ventas_count, top_productos: [{nombre, cantidad}], ganancias (igual a total_dia)
    """
    dia = request.args.get("dia")
    if not dia:
        dia = datetime.now().strftime("%Y-%m-%d")

    conn = get_conn()
    c = conn.cursor()
    # Totales del día
    c.execute("""
        SELECT 
            IFNULL(SUM(total), 0) as total_dia,
            COUNT(*) as ventas_count
        FROM ventas
        WHERE date(fecha) = date(?)
    """, (dia,))
    row = c.fetchone()
    total_dia = row["total_dia"] or 0
    ventas_count = row["ventas_count"] or 0

    # Top productos por cantidad
    c.execute("""
        SELECT p.nombre, SUM(v.cantidad) as cant
        FROM ventas v
        JOIN productos p ON p.id = v.producto_id
        WHERE date(v.fecha) = date(?)
        GROUP BY p.nombre
        ORDER BY cant DESC
        LIMIT 10
    """, (dia,))
    top_rows = c.fetchall()
    top_productos = [{"nombre": r["nombre"], "cantidad": r["cant"]} for r in top_rows]

    conn.close()

    return jsonify({
        "dia": dia,
        "total_dia": total_dia,
        "ventas_count": ventas_count,
        "ganancias": total_dia,  # si no manejas costos, ganancias = ventas
        "top_productos": top_productos
    })

# NUEVAS RUTAS PARA LOS BOTONES DE ELIMINAR Y AUMENTAR STOCK
@app.route("/api/producto/eliminar", methods=["POST"])
def api_eliminar_producto():
    try:
        data = request.get_json()
        if not data or 'codigo' not in data:
            return jsonify({"ok": False, "error": "Código no proporcionado"})
        
        codigo = data['codigo']
        conn = get_conn()
        c = conn.cursor()
        
        # Primero eliminamos las ventas asociadas a este producto
        c.execute("DELETE FROM ventas WHERE producto_id IN (SELECT id FROM productos WHERE codigo = ?)", (codigo,))
        # Luego eliminamos el producto
        c.execute("DELETE FROM productos WHERE codigo = ?", (codigo,))
        conn.commit()
        conn.close()
        
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})

@app.route("/api/producto/aumentar-stock", methods=["POST"])
def api_aumentar_stock():
    try:
        data = request.get_json()
        if not data or 'codigo' not in data:
            return jsonify({"ok": False, "error": "Código no proporcionado"})
        
        codigo = data['codigo']
        cantidad = data.get('cantidad', 1)
        
        conn = get_conn()
        c = conn.cursor()
        c.execute("UPDATE productos SET stock = stock + ? WHERE codigo = ?", (cantidad, codigo))
        conn.commit()
        conn.close()
        
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})

# --- Main ---
if __name__ == "__main__":
    crear_db()
    # Si quieres un placeholder por defecto, colócalo en static/images/placeholder.png
    app.run(host="0.0.0.0", port=5000, debug=False)
