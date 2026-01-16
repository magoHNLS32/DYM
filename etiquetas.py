import usb.core
import usb.util
import time

# -----------------------------
VENDOR_ID = 0x4b43  # reemplaza por tu impresora
PRODUCT_ID = 0x3538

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

def imprimir_codigo_barra(codigo, tipo=4):
    """
    tipo: tipo de código de barras
    0x02 = UPC-A
    0x03 = UPC-E
    0x04 = CODE39
    0x05 = ITF
    0x06 = CODABAR
    0x49 = CODE128 (algunas impresoras)
    """
    dev, ep_out = conectar_impresora()
    # Altura y ancho
    ep_out.write(b"\x1D\x68\x64")  # altura
    ep_out.write(b"\x1D\x77\x02")  # ancho
    ep_out.write(b"\x1D\x48\x02")  # mostrar número abajo
    # Imprimir código de barras
    ep_out.write(b"\x1D\x6B" + bytes([tipo]))
    ep_out.write(codigo.encode("utf-8") + b"\x00")  # null-terminated
    # Salto de línea
    ep_out.write(b"\r\n")
    # Corte de papel
    ep_out.write(b"\x1D\x56\x00")
    usb.util.dispose_resources(dev)
    time.sleep(0.5)

# -----------------------------
# Ejemplo de uso
print("Imprimiendo códigos de barras...")

imprimir_codigo_barra("123456789012", tipo=2)  # UPC-A
imprimir_codigo_barra("1234567", tipo=3)       # UPC-E
imprimir_codigo_barra("ABC123", tipo=4)        # CODE39
imprimir_codigo_barra("123456", tipo=5)        # ITF
imprimir_codigo_barra("A123B", tipo=6)         # CODABAR
imprimir_codigo_barra("1234567890", tipo=0x49) # CODE128 (si tu impresora lo soporta)
