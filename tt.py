import usb.core
import usb.util
import time
from datetime import datetime

# Configuración específica para TU impresora
VENDOR_ID = 0x4b43
PRODUCT_ID = 0x3538

def conectar_impresora():
    """Conecta con tu impresora específica"""
    try:
        # Buscar la impresora por sus IDs
        dev = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID)
        
        if dev is None:
            raise ValueError("Impresora no encontrada. Verifica la conexión.")
        
        print("Impresora encontrada!")
        
        # Detach kernel driver si está activo
        if dev.is_kernel_driver_active(0):
            try:
                dev.detach_kernel_driver(0)
                print("Driver de kernel desvinculado")
            except usb.core.USBError as e:
                print(f"Advertencia: No se pudo desvincular driver: {e}")
        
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
        
        print("Impresora configurada correctamente")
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

def imprimir_ticket(items, total):
    """Imprime un ticket de venta completo"""
    dev, ep_out = conectar_impresora()
    
    if ep_out is None:
        print("No se pudo conectar a la impresora")
        return False
    
    try:
        # Inicializar impresora
        ep_out.write(b'\x1B\x40')  # Comando de inicialización
        time.sleep(0.5)
        
        # Encabezado del ticket
        imprimir_linea(ep_out, "TICKET DE VENTA", grande=True, alinear_centro=True)
        imprimir_linea(ep_out, "-----------------------------", alinear_centro=True)
        imprimir_linea(ep_out, datetime.now().strftime("%d/%m/%Y %H:%M:%S"), alinear_centro=True)
        imprimir_linea(ep_out, " ")
        
        # Encabezado de columnas
        imprimir_linea(ep_out, "DESCRIPCION      CANT  TOTAL", negrita=True)
        imprimir_linea(ep_out, "-----------------------------")
        
        # Items de productos
        for item in items:
            # Formatear la línea para que se vea ordenada
            descripcion = item['nombre'][:16].ljust(16)
            cantidad = str(item['cantidad']).rjust(3)
            total_item = f"${item['total']:.2f}".rjust(7)
            linea = f"{descripcion} {cantidad} {total_item}"
            imprimir_linea(ep_out, linea)
        
        # Totales
        imprimir_linea(ep_out, "-----------------------------")
        imprimir_linea(ep_out, f"TOTAL: ${total:.2f}", grande=True, alinear_centro=True)
        
        # Pie de ticket
        imprimir_linea(ep_out, " ")
        imprimir_linea(ep_out, "Gracias por su compra!", negrita=True, alinear_centro=True)
        
        # Avanzar papel y cortar
        ep_out.write(b'\n\n\n')  # Avanzar papel
        ep_out.write(b'\x1D\x56\x00')  # Cortar papel (comando común)
        
        print("Ticket impreso exitosamente!")
        return True
        
    except Exception as e:
        print(f"Error durante la impresión: {e}")
        return False
    finally:
        # Liberar recursos
        if dev:
            usb.util.dispose_resources(dev)

# Función para probar la impresora
def prueba_impresora():
    """Función de prueba para verificar que la impresora funciona"""
    print("Iniciando prueba de impresora...")
    
    # Datos de ejemplo
    items_ejemplo = [
        {'nombre': 'Producto 1', 'cantidad': 2, 'total': 25.50},
        {'nombre': 'Producto 2 largo nombre', 'cantidad': 1, 'total': 15.00},
        {'nombre': 'Prod 3', 'cantidad': 3, 'total': 30.00}
    ]
    total_ejemplo = 70.50
    
    # Intentar imprimir
    return imprimir_ticket(items_ejemplo, total_ejemplo)

# Función para detectar información de la impresora
def info_impresora():
    """Muestra información detallada de la impresora"""
    try:
        dev = usb.core.find(idVendor=VENDOR_ID, idProduct=PRODUCT_ID)
        
        if dev is None:
            print("Impresora no encontrada")
            return
        
        print("=== INFORMACIÓN DE LA IMPRESORA ===")
        print(f"Vendor ID: 0x{dev.idVendor:04x}")
        print(f"Product ID: 0x{dev.idProduct:04x}")
        print(f"Fabricante: {dev.manufacturer}")
        print(f"Producto: {dev.product}")
        print(f"Número de serie: {dev.serial_number}")
        
        # Configuraciones disponibles
        for cfg in dev:
            print(f"Configuración: {cfg.bConfigurationValue}")
            for intf in cfg:
                print(f"  Interfaz: {intf.bInterfaceNumber}")
                for ep in intf:
                    print(f"    Endpoint: 0x{ep.bEndpointAddress:02x}")
        
    except Exception as e:
        print(f"Error obteniendo información: {e}")

if __name__ == "__main__":
    print("=== PRUEBA DE IMPRESORA TÉRMICA ===")
    print(f"Buscando impresora con ID: Vendor=0x{VENDOR_ID:04x}, Product=0x{PRODUCT_ID:04x}")
    
    # Mostrar información de la impresora
    info_impresora()
    
    print("\n=== INICIANDO PRUEBA DE IMPRESIÓN ===")
    if prueba_impresora():
        print("¡Prueba exitosa! La impresora está funcionando correctamente.")
    else:
        print("La prueba falló. Revisa la conexión y configuración.")
