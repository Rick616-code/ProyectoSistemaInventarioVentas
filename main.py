# SISTEMA DE GESTIÓN DE INVENTARIO Y CONTROL DE VENTAS

import sqlite3
import os
from datetime import datetime
from pyswip import Prolog

# 1.paradigma funcional: funciones puras de cálculo

def calcular_subtotal(precio, cantidad):
    """Devuelve el subtotal sin modificar los datos de entrada."""
    return round(precio * cantidad, 2)


def calcular_total(detalles):
    """Recibe lista de (precio, cantidad) y devuelve el total."""
    return round(sum(precio * cantidad for precio, cantidad in detalles), 2)


def calcular_valor_inventario(productos):
    """Recibe lista de (precio_venta, stock) y devuelve el valor total."""
    return round(sum(p * s for p, s in productos), 2)


def filtrar_por_categoria(productos, categoria):
    """Filtra productos por categoría (función pura)."""
    return [p for p in productos if p[2].lower() == categoria.lower()]


def promedio_ventas(totales):
    """Promedio de una lista de totales de venta."""
    if not totales:
        return 0.0
    return round(sum(totales) / len(totales), 2)

# 2. paradigma lógico: puente con Prolog

class MotorLogico:
    """Encapsula la conexión con SWI-Prolog mediante PySwip."""

    def __init__(self, archivo_reglas="reglas.pl"):
        self.prolog = Prolog()
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), archivo_reglas)
        self.prolog.consult(ruta)

    def _cargar_hechos(self, productos):
        """Carga los hechos producto(ID, Stock) en Prolog."""
        # limpiar hechos previos
        list(self.prolog.query("retractall(producto(_, _))"))
        for p in productos:
            # p = (id, codigo, nombre, categoria, precio_compra, precio_venta, stock)
            self.prolog.assertz(f"producto({p[0]}, {p[6]})")

    def productos_agotados(self, productos):
        self._cargar_hechos(productos)
        return [r["ID"] for r in self.prolog.query("agotado(ID)")]

    def productos_stock_bajo(self, productos):
        self._cargar_hechos(productos)
        return [r["ID"] for r in self.prolog.query("stock_bajo(ID)")]

    def puede_vender(self, productos, pid, cantidad):
        self._cargar_hechos(productos)
        consulta = f"puede_vender({pid}, {cantidad})"
        return bool(list(self.prolog.query(consulta)))

    def necesita_reposicion(self, productos):
        self._cargar_hechos(productos)
        return [r["ID"] for r in self.prolog.query("necesita_reposicion(ID)")]

# 3. paradigma multiparadigma: clase que integra todo

class SistemaInventario:

    def __init__(self, db_path="inventario.db", reglas="reglas.pl"):
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._crear_tablas()
        self.logica = MotorLogico(reglas)

    # base de datos
    def _crear_tablas(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS productos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo TEXT UNIQUE NOT NULL,
                nombre TEXT NOT NULL,
                categoria TEXT NOT NULL,
                precio_compra REAL NOT NULL,
                precio_venta REAL NOT NULL,
                stock INTEGER NOT NULL DEFAULT 0
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ventas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL,
                total REAL NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS detalle_venta (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venta_id INTEGER NOT NULL,
                producto_id INTEGER NOT NULL,
                cantidad INTEGER NOT NULL,
                subtotal REAL NOT NULL,
                FOREIGN KEY (venta_id) REFERENCES ventas(id),
                FOREIGN KEY (producto_id) REFERENCES productos(id)
            )
        """)
        self.conn.commit()

    def _productos_todos(self):
        cur = self.conn.execute("SELECT * FROM productos")
        return [tuple(r) for r in cur.fetchall()]

    def _buscar_producto(self, codigo):
        cur = self.conn.execute(
            "SELECT * FROM productos WHERE codigo = ?", (codigo,)
        )
        return cur.fetchone()

    # productos
    def registrar_producto(self, codigo, nombre, categoria,
                            precio_compra, precio_venta, stock):
        try:
            self.conn.execute(
                """INSERT INTO productos
                    (codigo, nombre, categoria, precio_compra, precio_venta, stock)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                (codigo, nombre, categoria, precio_compra, precio_venta, stock)
            )
            self.conn.commit()
            print("✔ Producto registrado correctamente.")
        except sqlite3.IntegrityError:
            print("✘ Error: el código ya existe.")

    def consultar_productos(self):
        productos = self._productos_todos()
        if not productos:
            print("No hay productos registrados.")
            return
        print(f"\n{'ID':<4}{'Código':<10}{'Nombre':<15}{'Categoría':<15}"
                f"{'P.Compra':<10}{'P.Venta':<10}{'Stock':<6}")
        print("-" * 70)
        for p in productos:
            print(f"{p[0]:<4}{p[1]:<10}{p[2]:<15}{p[3]:<15}"
                    f"{p[4]:<10.2f}{p[5]:<10.2f}{p[6]:<6}")

    def actualizar_producto(self, codigo, precio_venta=None, stock=None):
        prod = self._buscar_producto(codigo)
        if not prod:
            print("✘ Producto no encontrado.")
            return
        if precio_venta is not None:
            self.conn.execute(
                "UPDATE productos SET precio_venta = ? WHERE codigo = ?",
                (precio_venta, codigo)
            )
        if stock is not None:
            self.conn.execute(
                "UPDATE productos SET stock = ? WHERE codigo = ?",
                (stock, codigo)
            )
        self.conn.commit()
        print("✔ Producto actualizado.")

    def eliminar_producto(self, codigo):
        cur = self.conn.execute(
            "DELETE FROM productos WHERE codigo = ?", (codigo,)
        )
        self.conn.commit()
        if cur.rowcount:
            print("✔ Producto eliminado.")
        else:
            print("✘ Producto no encontrado.")

    # inventario
    def registrar_entrada(self, codigo, cantidad):
        prod = self._buscar_producto(codigo)
        if not prod:
            print("✘ Producto no encontrado.")
            return
        self.conn.execute(
            "UPDATE productos SET stock = stock + ? WHERE codigo = ?",
            (cantidad, codigo)
        )
        self.conn.commit()
        print(f"✔ Entrada registrada. Nuevo stock: {prod['stock'] + cantidad}")

    # ventas
    def registrar_venta(self, detalles):
        """
        detalles: lista de dicts {'codigo': str, 'cantidad': int}
        Aplica paradigma funcional (cálculo) + lógico (validación) + OOP.
        """
        if not detalles:
            print("✘ No se agregaron productos.")
            return

        # validar con Prolog
        productos = self._productos_todos()
        for d in detalles:
            prod = self._buscar_producto(d["codigo"])
            if not prod:
                print(f"✘ Producto {d['codigo']} no existe.")
                return
            pid = prod["id"]
            if not self.logica.puede_vender(productos, pid, d["cantidad"]):
                print(f"✘ Venta rechazada: stock insuficiente para "
                        f"{prod['nombre']}.")
                return

        # calcular con funciones puras
        items = []
        for d in detalles:
            prod = self._buscar_producto(d["codigo"])
            subtotal = calcular_subtotal(prod["precio_venta"], d["cantidad"])
            items.append((prod, d["cantidad"], subtotal))

        total = calcular_total([(p["precio_venta"], c) for p, c, _ in items])
        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # persistencia
        cur = self.conn.execute(
            "INSERT INTO ventas (fecha, total) VALUES (?, ?)", (fecha, total)
        )
        venta_id = cur.lastrowid

        for prod, cant, sub in items:
            self.conn.execute(
                """INSERT INTO detalle_venta
                    (venta_id, producto_id, cantidad, subtotal)
                    VALUES (?, ?, ?, ?)""",
                (venta_id, prod["id"], cant, sub)
            )
            self.conn.execute(
                "UPDATE productos SET stock = stock - ? WHERE id = ?",
                (cant, prod["id"])
            )

        self.conn.commit()

        # mostrar comprobante
        print("\n--- Boleta de venta ---")
        print(f"{'Producto':<15}{'Cant.':<8}{'Subtotal':<10}")
        print("-" * 35)
        for prod, cant, sub in items:
            print(f"{prod['nombre']:<15}{cant:<8}{sub:<10.2f}")
        print("-" * 35)
        print(f"{'TOTAL':<23}{total:<10.2f}")
        print("✔ Venta registrada correctamente.")

    def historial_ventas(self):
        cur = self.conn.execute(
            "SELECT id, fecha, total FROM ventas ORDER BY id DESC"
        )
        filas = cur.fetchall()
        if not filas:
            print("No hay ventas registradas.")
            return
        print(f"\n{'ID':<4}{'Fecha':<22}{'Total':<10}")
        print("-" * 40)
        for f in filas:
            print(f"{f['id']:<4}{f['fecha']:<22}{f['total']:<10.2f}")

    def ingresos_totales(self):
        cur = self.conn.execute("SELECT total FROM ventas")
        totales = [r["total"] for r in cur.fetchall()]
        print(f"\nIngresos totales: S/ {sum(totales):.2f}")
        print(f"Promedio por venta: S/ {promedio_ventas(totales):.2f}")
        print(f"Número de ventas: {len(totales)}")

    # alertas
    def alertas_inventario(self):
        productos = self._productos_todos()
        if not productos:
            print("No hay productos registrados.")
            return
        agotados = self.logica.productos_agotados(productos)
        bajos = self.logica.productos_stock_bajo(productos)

        print("\n--- ALERTAS DE INVENTARIO ---")
        if agotados:
            for pid in agotados:
                prod = next(p for p in productos if p[0] == pid)
                print(f"AGOTADO: {prod[2]}")
        if bajos:
            for pid in bajos:
                prod = next(p for p in productos if p[0] == pid)
                print(f"STOCK BAJO: {prod[2]} - {prod[6]} unidades")
        if not agotados and not bajos:
            print("Sin alertas. Todo el inventario está en orden.")

    # reportes
    def reporte_inventario(self):
        productos = self._productos_todos()
        if not productos:
            print("No hay productos registrados.")
            return
        pares = [(p[5], p[6]) for p in productos]
        valor = calcular_valor_inventario(pares)
        print("\n--- REPORTE DE INVENTARIO ---")
        self.consultar_productos()
        print(f"\nValor total del inventario: S/ {valor:.2f}")

    def reporte_por_categoria(self, categoria):
        productos = self._productos_todos()
        filtrados = filtrar_por_categoria(productos, categoria)
        if not filtrados:
            print(f"No hay productos en la categoría '{categoria}'.")
            return
        print(f"\n--- PRODUCTOS EN CATEGORÍA '{categoria}' ---")
        for p in filtrados:
            print(f"{p[2]:<15} Stock: {p[6]:<5} Precio: S/ {p[5]:.2f}")

# 4. interfaz de consola


def menu():
    print("""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
SISTEMA DE INVENTARIO Y VENTAS
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
1. Registrar producto
2. Consultar productos
3. Actualizar producto
4. Eliminar producto
5. Registrar entrada de inventario
6. Registrar venta
7. Historial de ventas
8. Alertas de inventario
9. Reporte de inventario
10. Ingresos totales
11. Productos por categoría
0. Salir
""")


def main():
    sistema = SistemaInventario()

    while True:
        menu()
        opcion = input("Seleccione una opción: ").strip()

        if opcion == "0":
            print("Hasta pronto.")
            break

        elif opcion == "1":
            codigo = input("Código: ").strip()
            nombre = input("Nombre: ").strip()
            categoria = input("Categoría: ").strip()
            pc = float(input("Precio de compra: "))
            pv = float(input("Precio de venta: "))
            stock = int(input("Stock inicial: "))
            sistema.registrar_producto(codigo, nombre, categoria, pc, pv, stock)

        elif opcion == "2":
            sistema.consultar_productos()

        elif opcion == "3":
            codigo = input("Código del producto: ").strip()
            pv = input("Nuevo precio de venta (Enter para omitir): ").strip()
            st = input("Nuevo stock (Enter para omitir): ").strip()
            sistema.actualizar_producto(
                codigo,
                float(pv) if pv else None,
                int(st) if st else None
            )

        elif opcion == "4":
            codigo = input("Código a eliminar: ").strip()
            sistema.eliminar_producto(codigo)

        elif opcion == "5":
            codigo = input("Código del producto: ").strip()
            cantidad = int(input("Cantidad a ingresar: "))
            sistema.registrar_entrada(codigo, cantidad)

        elif opcion == "6":
            detalles = []
            while True:
                codigo = input("Código del producto (Enter para terminar): ").strip()
                if not codigo:
                    break
                cantidad = int(input("Cantidad: "))
                detalles.append({"codigo": codigo, "cantidad": cantidad})
            sistema.registrar_venta(detalles)

        elif opcion == "7":
            sistema.historial_ventas()

        elif opcion == "8":
            sistema.alertas_inventario()

        elif opcion == "9":
            sistema.reporte_inventario()

        elif opcion == "10":
            sistema.ingresos_totales()

        elif opcion == "11":
            categoria = input("Categoría a filtrar: ").strip()
            sistema.reporte_por_categoria(categoria)

        else:
            print("Opción inválida.")

if __name__ == "__main__":
    main()