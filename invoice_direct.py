"""
InvoiceDirect - Sistema de Inventario y Facturación con Ticket térmico
---------------------------------------------------------------------- 
Autor: David Real (mejorado)
Versión: 1.3

Mejoras:
- IDs únicos para Treeview
- Validaciones fuertes
- Logs de impresión
- Guardado de factura con microsegundos
- Refrescos centralizados
- Mensajes centralizados
- Formato de ticket ESC/POS más claro
"""

import subprocess
import platform
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import json, os, uuid, datetime
from datetime import datetime

# Carpeta fija en Documentos del usuario
DOCUMENTS = os.path.join(os.path.expanduser("~"), "Documents", "InvoiceDirect")

# Subcarpetas y archivos
DATOS_DIR       = os.path.join(DOCUMENTS, "datos")
FACTURAS_DIR    = os.path.join(DATOS_DIR, "facturas")
INVENTARIO_FILE = os.path.join(DATOS_DIR, "inventario.json")
LOG_FILE        = os.path.join(DATOS_DIR, "facturas.log")

# Crear carpetas si no existen
os.makedirs(DATOS_DIR, exist_ok=True)
os.makedirs(FACTURAS_DIR, exist_ok=True)

# ======================
# Impresión ESC/POS (opcional)
# ======================
try:
    from escpos.printer import Usb
except Exception:
    Usb = None  # Si no está instalada o falla, seguimos guardando TXT

VENDOR_ID  = 0x04B8  # EPSON
PRODUCT_ID = 0x0202  # TM-T81

# ======================
# Rutas y carpetas
# ======================
BASE_DIR         = os.path.dirname(os.path.abspath(__file__))
DATOS_DIR        = os.path.join(BASE_DIR, "datos")
FACTURAS_DIR     = os.path.join(DATOS_DIR, "facturas")
INVENTARIO_FILE  = os.path.join(DATOS_DIR, "inventario.json")
LOG_FILE         = os.path.join(DATOS_DIR, "facturas.log")

os.makedirs(DATOS_DIR, exist_ok=True)
os.makedirs(FACTURAS_DIR, exist_ok=True)

# ======================
# Mensajes centralizados
# ======================
MSJ = {
    "error_precio": "Precio inválido.",
    "error_cantidad": "Cantidad inválida.",
    "info_seleccionar": "Selecciona un artículo.",
    "warning_sin_items": "No hay artículos en la factura.",
    "exito_guardado": "Factura guardada correctamente.",
    "exito_impreso": "Factura impresa y guardada."
}

# ======================
# Utilidades
# ======================
def cargar_inventario():
    if os.path.exists(INVENTARIO_FILE):
        with open(INVENTARIO_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def guardar_inventario(inventario):
    with open(INVENTARIO_FILE, "w", encoding="utf-8") as f:
        json.dump(inventario, f, indent=4, ensure_ascii=False)

def log_factura(texto):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {texto}\n")

def ancho_fijo(texto, ancho=32):
    txt = str(texto)
    return txt[:ancho].ljust(ancho)

def linea_item(nombre, precio, ancho=32):
    precio_str = f"${precio:.2f}"
    espacio = ancho - len(precio_str) - 1
    return ancho_fijo(nombre, espacio) + " " + precio_str

def imprimir_ticket_escpos(encabezado, items, total, pie=None, ancho_max=32):
    """
    Función ESC/POS más tolerante:
    - Ajusta automáticamente las líneas al ancho máximo.
    - Evita que el texto se corra o se corte.
    - Centra encabezados y pies opcionalmente.
    
    ancho_max: número de caracteres por línea (ajustable si la impresora tiene más o menos).
    """
    if Usb is None:
        raise RuntimeError("python-escpos no está disponible")

    p = Usb(VENDOR_ID, PRODUCT_ID)

    # Línea separadora
    separador = "-" * ancho_max + "\n"

    # Encabezado centrado
    p.text(separador)
    for line in encabezado:
        line = line.strip()
        if len(line) > ancho_max:
            # Si la línea es muy larga, se parte en varias
            for i in range(0, len(line), ancho_max):
                p.text(line[i:i+ancho_max] + "\n")
        else:
            # Centrar el texto
            espacios = (ancho_max - len(line)) // 2
            p.text(" " * espacios + line + "\n")
    p.text(separador)

    # Items de la factura
    for it in items:
        nombre = it["nombre"]
        subtotal_str = f"${it['subtotal']:.2f}"
        precio_str = f"{it['precio']:.2f}"
        cantidad_str = str(it['cantidad'])

        # Ajustar nombre si es muy largo
        if len(nombre) > ancho_max - len(subtotal_str) - 1:
            nombre = nombre[:ancho_max - len(subtotal_str) - 1]

        linea = nombre.ljust(ancho_max - len(subtotal_str) - 1) + " " + subtotal_str
        p.text(linea + "\n")
        # Cantidad x precio debajo
        p.text(f"  {cantidad_str} x ${precio_str}".ljust(ancho_max) + "\n")

    p.text(separador)
    total_str = f"${total:.2f}"
    p.text("TOTAL".ljust(ancho_max - len(total_str) - 1) + " " + total_str + "\n")
    p.text(separador)

    if pie:
        for line in pie:
            line = line.strip()
            if len(line) > ancho_max:
                for i in range(0, len(line), ancho_max):
                    p.text(line[i:i+ancho_max] + "\n")
            else:
                espacios = (ancho_max - len(line)) // 2
                p.text(" " * espacios + line + "\n")

    p.text("\n\n")
    p.cut()

# ======================
# App principal
# ======================
class InvoiceDirectApp:
    def __init__(self, root):
        self.root = root
        self.root.title("InvoiceDirect - Facturación")
        self.inventario = cargar_inventario()
        self.factura_items = []

        # Notebook
        self.nb = ttk.Notebook(root)
        self.frm_inv = ttk.Frame(self.nb)
        self.frm_fac = ttk.Frame(self.nb)
        self.nb.add(self.frm_inv, text="Inventario")
        self.nb.add(self.frm_fac, text="Facturación")
        self.nb.pack(fill="both", expand=True)

        self._ui_inventario()
        self._ui_facturacion()

        self.nb.bind("<<NotebookTabChanged>>", self._on_tab_change)
        self.refresh_all()

    # ---------------- Inventario ----------------
    def _ui_inventario(self):
        cols = ("Nombre", "Precio")
        self.tree_inv = ttk.Treeview(self.frm_inv, columns=cols, show="headings", height=10)
        for c in cols:
            self.tree_inv.heading(c, text=c)
            self.tree_inv.column(c, width=220 if c=="Nombre" else 100, anchor="w")
        self.tree_inv.pack(fill="both", expand=True, padx=8, pady=8)

        frm_form = ttk.Frame(self.frm_inv); frm_form.pack(fill="x", padx=8, pady=4)
        ttk.Label(frm_form, text="Nombre:").grid(row=0,column=0,sticky="w")
        ttk.Label(frm_form, text="Precio:").grid(row=0,column=2,sticky="w")
        self.ent_nombre = ttk.Entry(frm_form, width=30); self.ent_nombre.grid(row=0,column=1,padx=4,pady=2)
        self.ent_precio = ttk.Entry(frm_form, width=12); self.ent_precio.grid(row=0,column=3,padx=4,pady=2)

        frm_btns = ttk.Frame(self.frm_inv); frm_btns.pack(fill="x", padx=8, pady=8)
        ttk.Button(frm_btns, text="Agregar",  command=self._inv_agregar).pack(side="left", padx=4)
        ttk.Button(frm_btns, text="Editar",   command=self._inv_editar).pack(side="left", padx=4)
        ttk.Button(frm_btns, text="Eliminar", command=self._inv_eliminar).pack(side="left", padx=4)
        ttk.Button(frm_btns, text="Refrescar",command=self.refresh_all).pack(side="left", padx=4)

    def _inv_agregar(self):
        nombre = self.ent_nombre.get().strip()
        try: precio = float(self.ent_precio.get().strip())
        except: messagebox.showerror("Error", MSJ["error_precio"]); return
        if not nombre: messagebox.showerror("Error","El nombre no puede estar vacío."); return
        self.inventario.append({"id": str(uuid.uuid4()),"nombre": nombre,"precio": precio})
        guardar_inventario(self.inventario)
        self.ent_nombre.delete(0, tk.END); self.ent_precio.delete(0, tk.END)
        self.refresh_all()

    def _inv_editar(self):
        sel = self.tree_inv.selection()
        if not sel: messagebox.showinfo("Info", MSJ["info_seleccionar"]); return
        idx = sel[0]; art = self.inventario[int(idx)]
        nuevo_nombre = simpledialog.askstring("Editar","Nuevo nombre:",initialvalue=art["nombre"],parent=self.root)
        if not nuevo_nombre: return
        try: nuevo_precio = float(simpledialog.askstring("Editar","Nuevo precio:",initialvalue=str(art["precio"]),parent=self.root))
        except: messagebox.showerror("Error",MSJ["error_precio"]); return
        self.inventario[int(idx)] = {"id": art["id"], "nombre": nuevo_nombre, "precio": nuevo_precio}
        guardar_inventario(self.inventario)
        self.refresh_all()

    def _inv_eliminar(self):
        sel = self.tree_inv.selection()
        if not sel: messagebox.showinfo("Info", MSJ["info_seleccionar"]); return
        idx = sel[0]; art = self.inventario[int(idx)]
        if messagebox.askyesno("Confirmar", f"¿Eliminar '{art['nombre']}'?"):
            self.inventario.pop(int(idx))
            guardar_inventario(self.inventario)
            self.refresh_all()

    # ---------------- Facturación ----------------
    def _ui_facturacion(self):
        top = ttk.Frame(self.frm_fac); top.pack(fill="x", padx=8,pady=6)
        ttk.Label(top, text="Cliente:").pack(side="left")
        self.ent_cliente = ttk.Entry(top, width=30); self.ent_cliente.pack(side="left", padx=6)

        ttk.Label(self.frm_fac, text="Inventario (selecciona y agrega a factura):").pack(anchor="w", padx=8)
        cols_inv = ("Nombre","Precio")
        self.tree_inv_fac = ttk.Treeview(self.frm_fac, columns=cols_inv, show="headings", height=7)
        for c in cols_inv:
            self.tree_inv_fac.heading(c,text=c)
            self.tree_inv_fac.column(c,width=220 if c=="Nombre" else 100, anchor="w")
        self.tree_inv_fac.pack(fill="x", padx=8,pady=4)

        btns_inv = ttk.Frame(self.frm_fac); btns_inv.pack(fill="x", padx=8,pady=4)
        ttk.Button(btns_inv,text="Agregar a factura",command=self._fac_agregar_desde_inventario).pack(side="left", padx=4)
        ttk.Button(btns_inv,text="Refrescar lista",command=self.refresh_all).pack(side="left", padx=4)

        # Concepto libre
        sep = ttk.Separator(self.frm_fac, orient="horizontal"); sep.pack(fill="x", padx=8,pady=6)
        libre = ttk.Frame(self.frm_fac); libre.pack(fill="x", padx=8,pady=4)
        ttk.Label(libre,text="Concepto libre:").grid(row=0,column=0,sticky="w")
        ttk.Label(libre,text="Precio:").grid(row=0,column=2,sticky="w")
        ttk.Label(libre,text="Cantidad:").grid(row=0,column=4,sticky="w")
        self.ent_libre_nombre = ttk.Entry(libre,width=30); self.ent_libre_nombre.grid(row=0,column=1,padx=4)
        self.ent_libre_precio = ttk.Entry(libre,width=10); self.ent_libre_precio.grid(row=0,column=3,padx=4)
        self.ent_libre_cantidad = ttk.Entry(libre,width=6); self.ent_libre_cantidad.grid(row=0,column=5,padx=4)
        ttk.Button(libre,text="Agregar concepto",command=self._fac_agregar_libre).grid(row=0,column=6,padx=6)

        ttk.Label(self.frm_fac,text="Factura actual:").pack(anchor="w", padx=8, pady=(8,0))
        cols_fac = ("Nombre","Cantidad","Precio","Subtotal")
        self.tree_fac = ttk.Treeview(self.frm_fac, columns=cols_fac, show="headings", height=8)
        for c in cols_fac:
            self.tree_fac.heading(c,text=c)
            self.tree_fac.column(c,width=150 if c=="Nombre" else 90, anchor="w")
        self.tree_fac.pack(fill="both", expand=True, padx=8,pady=6)

        btns_fac = ttk.Frame(self.frm_fac); btns_fac.pack(fill="x", padx=8,pady=8)
        ttk.Button(btns_fac,text="Eliminar de factura",command=self._fac_eliminar_item).pack(side="left", padx=4)
        ttk.Button(btns_fac,text="Vaciar factura",command=self._fac_vaciar).pack(side="left", padx=4)
        ttk.Button(btns_fac,text="Generar + Imprimir",command=self._fac_generar_imprimir).pack(side="right", padx=4)

    # ---------------- Refrescos ----------------
    def refresh_all(self):
        self._refrescar_inventario()
        self._refrescar_inv_en_factura()
        self._refrescar_listado_factura()

    def _refrescar_inventario(self):
        for it in self.tree_inv.get_children(): self.tree_inv.delete(it)
        for idx,a in enumerate(self.inventario): self.tree_inv.insert("", "end", iid=str(idx), values=(a["nombre"], a["precio"]))

    def _refrescar_inv_en_factura(self):
        for it in self.tree_inv_fac.get_children(): self.tree_inv_fac.delete(it)
        for idx,a in enumerate(self.inventario): self.tree_inv_fac.insert("", "end", iid=str(idx), values=(a["nombre"], a["precio"]))

    def _refrescar_listado_factura(self):
        for it in self.tree_fac.get_children(): self.tree_fac.delete(it)
        for idx,it in enumerate(self.factura_items):
            self.tree_fac.insert("", "end", iid=str(idx),
                                 values=(it["nombre"], it["cantidad"], f"{it['precio']:.2f}", f"{it['subtotal']:.2f}"))

    # ---------------- Facturación ----------------
    def _leer_ticket_numero(self):
        ruta_contador = os.path.join(FACTURAS_DIR, "contador_ticket.txt")
        if os.path.exists(ruta_contador):
            with open(ruta_contador, "r") as f:
                try:
                    return int(f.read().strip())
                except:
                    return 0
        return 0

    def _guardar_ticket_numero(self, numero):
        ruta_contador = os.path.join(FACTURAS_DIR, "contador_ticket.txt")
        with open(ruta_contador, "w") as f:
            f.write(str(numero))

    def _fac_agregar_desde_inventario(self):
        sel = self.tree_inv_fac.selection()
        if not sel:
            messagebox.showinfo("Info", MSJ["info_seleccionar"])
            return
        for iid in sel:
            idx = int(iid)
            art = self.inventario[idx]
            try:
                cant = int(simpledialog.askstring("Cantidad", f"Cantidad para '{art['nombre']}':", parent=self.root) or "1")
            except:
                cant = 1
            cant = max(1, cant)
            subtotal = cant * float(art["precio"])
            self.factura_items.append({
                "nombre": art["nombre"],
                "cantidad": cant,
                "precio": float(art["precio"]),
                "subtotal": subtotal,
                "iva": art.get("iva", 16)  # IVA en %; si no existe, usa 16%
            })
        self._refrescar_listado_factura()


    def _fac_agregar_libre(self):
        nombre = self.ent_libre_nombre.get().strip()
        try:
            precio = float(self.ent_libre_precio.get().strip())
        except:
            messagebox.showerror("Error", MSJ["error_precio"])
            return
        try:
            cantidad = int(self.ent_libre_cantidad.get().strip() or "1")
        except:
            messagebox.showerror("Error", MSJ["error_cantidad"])
            return
        if not nombre:
            messagebox.showerror("Error", "El concepto debe tener nombre.")
            return
        subtotal = precio * cantidad
        self.factura_items.append({
            "nombre": nombre,
            "cantidad": cantidad,
            "precio": precio,
            "subtotal": subtotal,
            "iva": 16  # IVA fijo en % para conceptos libres
        })
        self.ent_libre_nombre.delete(0, tk.END)
        self.ent_libre_precio.delete(0, tk.END)
        self.ent_libre_cantidad.delete(0, tk.END)
        self._refrescar_listado_factura()

    def _fac_eliminar_item(self):
        sel = self.tree_fac.selection()
        if not sel:
            return
        idx = int(sel[0])
        self.factura_items.pop(idx)
        self._refrescar_listado_factura()

    def _fac_vaciar(self):
        if messagebox.askyesno("Confirmar", "¿Vaciar todos los items de la factura?"):
            self.factura_items = []
            self._refrescar_listado_factura()

    def _fac_generar_imprimir(self):
        if not self.factura_items:
            messagebox.showwarning("Atención", MSJ["warning_sin_items"])
            return

        # Leer y aumentar contador
        numero_ticket = self._leer_ticket_numero() + 1
        self._guardar_ticket_numero(numero_ticket)

        cliente = self.ent_cliente.get().strip().title() or "Cliente"
        ahora = datetime.now()
        ahora_str = ahora.strftime("%Y-%m-%d %H:%M:%S")
        ahora_fn = ahora.strftime("%Y%m%d_%H%M%S_%f")

        # Calcular subtotal e IVA total
        subtotal = 0
        iva_total = 0
        for it in self.factura_items:
            cantidad = it["cantidad"]
            precio_unit = it["precio"]
            iva_rate = it.get("iva", 0) / 100
            subtotal += cantidad * precio_unit
            iva_total += (cantidad * precio_unit) * iva_rate

        total = subtotal + iva_total

        # Generar TXT con número real
        lineas = [
            f"Ticket n°:{numero_ticket} - InvoiceDirect",
            f"G&S Refacciones y Accesorios",
            f"Fecha: {ahora_str}",
            "Diego Diaz de Berlanga 514",
            "Valle de Santo Santo Domingo 1er Sector",
            "RFC GAMB830203U84",
            "81-2440-7199",
            f"Cliente: {cliente}",
            "-"*32
        ]
        for it in self.factura_items:
            lineas.append(linea_item(it["nombre"], it["subtotal"]))
            lineas.append(f"  {it['cantidad']} x ${it['precio']:.2f}")
        lineas.append("-"*32)
        lineas.append(linea_item("SUBTOTAL", subtotal))
        lineas.append(linea_item("IVA TOTAL", iva_total))
        lineas.append(linea_item("TOTAL", total))
        lineas.append("-"*32)
        lineas.append("¡Gracias por su compra!")

        ruta_txt = os.path.join(FACTURAS_DIR, f"factura_{ahora_fn}.txt")
        with open(ruta_txt, "w", encoding="utf-8") as f:
            f.write("\n".join(lineas) + "\n")

        # Abrir automáticamente el archivo para imprimir
        try:
            if platform.system() == "Windows":
                subprocess.Popen(["notepad.exe", ruta_txt])
            else:
                messagebox.showinfo("Info", f"Factura guardada en:\n{ruta_txt}")
        except Exception as e:
            messagebox.showwarning("Aviso", f"No se pudo abrir automáticamente:\n{e}\nFactura guardada en:\n{ruta_txt}")

        messagebox.showinfo("Éxito", MSJ['exito_guardado'])

        # Limpiar factura
        self.factura_items = []
        self._refrescar_listado_factura()


    # ---------------- Eventos ----------------
    def _on_tab_change(self, _evt):
        self.refresh_all()

# ======================
# Main
# ======================
if __name__ == "__main__":
    root = tk.Tk()                 # Crear ventana principal
    app = InvoiceDirectApp(root)    # Crear la app
    root.mainloop()         

