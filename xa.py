# terminal_web.py
from flask import Flask, render_template, request, redirect, url_for, jsonify
import sqlite3
import os
from werkzeug.utils import secure_filename
from datetime import datetime
from escpos.printer import Usb
import usb.core
import usb.util
import time
from num2words import num2words


# -----------------------------
# Funciones de impresión ESC/POS
VENDOR_ID = 0x4b43
PRODUCT_ID = 0x3538

# --- Configuración ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "inventario.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "images")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

def conectar_impresora():
    dev = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID)
    if dev is None:
        raise ValueError("Impresora no encontrada")
    if dev.is_kernel_driver_active(0):
        dev.detach_kernel_driver(0)
    dev.set_configuration()
    cfg = dev.get_active_configuration()
    intf = cfg[(0,0)]
    ep_out = usb.util.find_descriptor(
        intf,
        custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
    )
    return dev, ep_out

def imprimir_linea(linea, ep_out, negrita=False, letra_grande=False):
    data = b""

    # Activar estilo
    if letra_grande:
        data += b"\x1B\x21\x30"  # doble ancho + doble alto
    elif negrita:
        data += b"\x1B\x21\x08"  # solo negrita
    else:
        data += b"\x1B\x21\x00"  # normal

    # Convertir línea a bytes, usar \r\n para asegurar salto de línea
    data += (linea + "\r\n").encode("utf-8")

    # Restaurar tamaño normal
    data += b"\x1B\x21\x00"

    ep_out.write(data)
    # Aumentar la pausa para dar tiempo a la impresora a procesar la línea
    time.sleep(0.2)


def conectar_impresora():
    dev = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID)
    if dev is None:
        raise ValueError("Impresora no encontrada")
    if dev.is_kernel_driver_active(0):
        try:
            dev.detach_kernel_driver(0)
        except usb.core.USBError as e:
            # Manejar el caso si no se puede desvincular el driver
            pass
    dev.set_configuration()
    cfg = dev.get_active_configuration()
    intf = cfg[(0,0)]
    ep_out = usb.util.find_descriptor(
        intf,
        custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
    )
    # Aquí se añade una pequeña pausa para asegurar la inicialización
    time.sleep(0.5)
    return dev, ep_out


def imprimir_ticket(vendidos, total):
    print("DEBUG vendidos:", vendidos)
    
    dev, ep_out = conectar_impresora()
    
    # Enviar un comando de "calentamiento" para evitar que el primer comando falle
    ep_out.write(b'\n')

    # Título grande y cabecera
    imprimir_linea("TICKET DE VENTA", ep_out, letra_grande=True)
    imprimir_linea("------------------------------", ep_out, negrita=True)
    imprimir_linea("DESCRIPCION      CANT. IMPORTE", ep_out, negrita=True)
    imprimir_linea("------------------------------", ep_out)

    # Detalle de productos
    for item in vendidos:
        time.sleep(0.1)
        # Formatear la línea con anchos fijos
        descripcion = item['nombre'][:17].ljust(17)
        cantidad = f"x{item['cantidad']}".rjust(4)
        importe = f"${item['total']:.2f}".rjust(8)
        linea = f"{descripcion}{cantidad}{importe}"
        imprimir_linea(linea, ep_out)

    imprimir_linea("------------------------------", ep_out, negrita=True)
    imprimir_linea(f"TOTAL: ${total:.2f}", ep_out, letra_grande=True)

    # Calcular e imprimir el total de artículos
    total_articulos = sum(item['cantidad'] for item in vendidos)
    imprimir_linea(f"# Articulo(s): {total_articulos}", ep_out, negrita=True)

    imprimir_linea("Cantidad en letra:", ep_out, negrita=True)
    total_en_letras = num2words(total, lang="es")
    total_en_letras = '(' + total_en_letras + ')'
    imprimir_linea(total_en_letras, ep_out, negrita=True)

    imprimir_linea("\nGracias por su compra!", ep_out, negrita=True)
    imprimir_linea("\n", ep_out, negrita=True)
    imprimir_linea("\n", ep_out, negrita=True)
    imprimir_linea("\n", ep_out, negrita=True)

    # Corte de papel
    ep_out.write(b"\x1D\x56\x00")
    usb.util.dispose_resources(dev)
    time.sleep(0.5)
    
def imprimir_etiqueta_code39(codigo_producto, nombre_producto):
    """
    Función que imprime la etiqueta con el nombre y el código de barras CODE39.
    """
    try:
        dev, ep_out = conectar_impresora()
        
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
                imprimir_ticket(vendidos, total_general)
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
    Recibe los datos del formulario y envía la tarea a la impresora.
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
    app.run(debug=True)

