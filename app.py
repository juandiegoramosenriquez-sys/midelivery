from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from utils import json_db
import os

from fpdf import FPDF
from flask import send_file
import io
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "cambia-esto-por-algo-seguro-luego"
app.config["UPLOAD_FOLDER"] = "static/uploads"
EXTENSIONES_PERMITIDAS = {"png", "jpg", "jpeg", "gif", "webp"}

def archivo_permitido(nombre):
    return "." in nombre and nombre.rsplit(".", 1)[1].lower() in EXTENSIONES_PERMITIDAS

# ---------- DECORADORES ----------
def login_required(f):
    @wraps(f)
    def decorada(*args, **kwargs):
        if "usuario_id" not in session:
            flash("Debes iniciar sesión primero", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorada

def rol_requerido(*roles):
    def decorador(f):
        @wraps(f)
        def decorada(*args, **kwargs):
            if "usuario_id" not in session:
                flash("Debes iniciar sesión", "warning")
                return redirect(url_for("login"))
            if session.get("rol") not in roles:
                flash("No tienes permiso para acceder aquí", "danger")
                return redirect(url_for("inicio"))
            return f(*args, **kwargs)
        return decorada
    return decorador

# ---------- INICIO ----------
@app.route("/")
def inicio():
    return render_template("inicio.html")

# ---------- REGISTRO ----------
@app.route("/registro", methods=["GET", "POST"])
def registro():
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        rol = request.form.get("rol", "cliente")
        direccion = request.form.get("direccion", "").strip()

        if not nombre or not email or not password:
            flash("Todos los campos son obligatorios", "danger")
            return redirect(url_for("registro"))

        if len(password) < 6:
            flash("La contraseña debe tener al menos 6 caracteres", "danger")
            return redirect(url_for("registro"))

        usuarios = json_db.leer("usuarios.json")
        if any(u["email"] == email for u in usuarios):
            flash("Ese email ya está registrado", "danger")
            return redirect(url_for("registro"))

        nuevo = {
            "nombre": nombre,
            "email": email,
            "password": generate_password_hash(password),
            "rol": rol,
            "direccion": direccion,
            "activo": True
        }
        json_db.agregar("usuarios.json", nuevo)
        flash("¡Registro exitoso! Ahora inicia sesión", "success")
        return redirect(url_for("login"))

    return render_template("registro.html")

# ---------- LOGIN ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        usuarios = json_db.leer("usuarios.json")
        usuario = next((u for u in usuarios if u["email"] == email), None)

        if usuario and check_password_hash(usuario["password"], password):
            if not usuario.get("activo", True):
                flash("Tu cuenta está desactivada", "danger")
                return redirect(url_for("login"))

            session["usuario_id"] = usuario["id"]
            session["nombre"] = usuario["nombre"]
            session["rol"] = usuario["rol"]
            flash(f"Bienvenido, {usuario['nombre']} 👋", "success")
            return redirect(url_for("inicio"))

        flash("Email o contraseña incorrectos", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")

# ---------- LOGOUT ----------
@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada correctamente", "info")
    return redirect(url_for("inicio"))

# ---------- PERFIL ----------
@app.route("/perfil")
@login_required
def perfil():
    usuario = json_db.buscar_por_id("usuarios.json", session["usuario_id"])
    return render_template("perfil.html", usuario=usuario)

# ---------- RESTAURANTES (público) ----------
@app.route("/restaurantes")
def lista_restaurantes():
    categoria = request.args.get("categoria", "")
    restaurantes = json_db.leer("restaurantes.json")
    restaurantes = [r for r in restaurantes if r.get("activo") and r.get("aprobado")]
    if categoria:
        restaurantes = [r for r in restaurantes if r.get("categoria") == categoria]
    categorias = ["Pizzas", "Hamburguesas", "Sushi", "Pollos", "Postres", "Bebidas", "Otros"]
    return render_template("restaurantes/lista.html",
                           restaurantes=restaurantes,
                           categorias=categorias,
                           categoria_actual=categoria)

@app.route("/restaurante/<int:id>")
def ver_restaurante(id):
    restaurante = json_db.buscar_por_id("restaurantes.json", id)
    if not restaurante or not restaurante.get("activo"):
        flash("Restaurante no encontrado", "danger")
        return redirect(url_for("lista_restaurantes"))
    platos = json_db.leer("platos.json")
    platos = [p for p in platos if p.get("restaurante_id") == id and p.get("disponible")]
    return render_template("restaurantes/detalle.html", restaurante=restaurante, platos=platos)

# ---------- RESTAURANTES (dueño) ----------
@app.route("/mi-restaurante", methods=["GET", "POST"])
@rol_requerido("restaurante")
def mi_restaurante():
    restaurantes = json_db.leer("restaurantes.json")
    mio = next((r for r in restaurantes if r.get("dueno_id") == session["usuario_id"]), None)

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        categoria = request.form.get("categoria", "")
        direccion = request.form.get("direccion", "").strip()

        if not nombre or not categoria:
            flash("Nombre y categoría son obligatorios", "danger")
            return redirect(url_for("mi_restaurante"))

        logo_nombre = mio["logo"] if mio else ""
        archivo = request.files.get("logo")
        if archivo and archivo.filename and archivo_permitido(archivo.filename):
            os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
            logo_nombre = secure_filename(f"rest_{session['usuario_id']}_{archivo.filename}")
            archivo.save(os.path.join(app.config["UPLOAD_FOLDER"], logo_nombre))

        datos = {
            "nombre": nombre,
            "descripcion": descripcion,
            "categoria": categoria,
            "direccion": direccion,
            "logo": logo_nombre,
            "dueno_id": session["usuario_id"],
            "activo": True
        }

        if mio:
            json_db.actualizar("restaurantes.json", mio["id"], datos)
            flash("Restaurante actualizado ✅", "success")
        else:
            datos["aprobado"] = False
            json_db.agregar("restaurantes.json", datos)
            flash("Restaurante creado. Espera aprobación del admin.", "info")
        return redirect(url_for("mi_restaurante"))

    return render_template("restaurantes/mi_restaurante.html", restaurante=mio)

# ---------- ADMIN: restaurantes ----------
@app.route("/admin/restaurantes")
@rol_requerido("admin")
def admin_restaurantes():
    restaurantes = json_db.leer("restaurantes.json")
    return render_template("admin/restaurantes.html", restaurantes=restaurantes)

@app.route("/admin/restaurante/<int:id>/aprobar")
@rol_requerido("admin")
def aprobar_restaurante(id):
    json_db.actualizar("restaurantes.json", id, {"aprobado": True})
    flash("Restaurante aprobado ✅", "success")
    return redirect(url_for("admin_restaurantes"))

@app.route("/admin/restaurante/<int:id>/rechazar")
@rol_requerido("admin")
def rechazar_restaurante(id):
    json_db.actualizar("restaurantes.json", id, {"aprobado": False})
    flash("Restaurante rechazado", "warning")
    return redirect(url_for("admin_restaurantes"))

# ---------- PLATOS (dueño del restaurante) ----------
def obtener_mi_restaurante():
    restaurantes = json_db.leer("restaurantes.json")
    return next((r for r in restaurantes if r.get("dueno_id") == session.get("usuario_id")), None)

@app.route("/mis-platos")
@rol_requerido("restaurante")
def mis_platos():
    mi_rest = obtener_mi_restaurante()
    if not mi_rest:
        flash("Primero crea tu restaurante", "warning")
        return redirect(url_for("mi_restaurante"))
    platos = json_db.leer("platos.json")
    mis = [p for p in platos if p.get("restaurante_id") == mi_rest["id"]]
    return render_template("platos/mis_platos.html", platos=mis, restaurante=mi_rest)

@app.route("/plato/nuevo", methods=["GET", "POST"])
@rol_requerido("restaurante")
def nuevo_plato():
    mi_rest = obtener_mi_restaurante()
    if not mi_rest:
        flash("Primero crea tu restaurante", "warning")
        return redirect(url_for("mi_restaurante"))

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        precio = request.form.get("precio", "0")
        categoria = request.form.get("categoria", "").strip()

        if not nombre or not precio:
            flash("Nombre y precio son obligatorios", "danger")
            return redirect(url_for("nuevo_plato"))

        try:
            precio = float(precio)
            if precio <= 0:
                raise ValueError
        except ValueError:
            flash("Precio inválido", "danger")
            return redirect(url_for("nuevo_plato"))

        imagen_nombre = ""
        archivo = request.files.get("imagen")
        if archivo and archivo.filename and archivo_permitido(archivo.filename):
            os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
            imagen_nombre = secure_filename(f"plato_{mi_rest['id']}_{archivo.filename}")
            archivo.save(os.path.join(app.config["UPLOAD_FOLDER"], imagen_nombre))

        json_db.agregar("platos.json", {
            "restaurante_id": mi_rest["id"],
            "nombre": nombre,
            "descripcion": descripcion,
            "precio": precio,
            "categoria": categoria,
            "imagen": imagen_nombre,
            "disponible": True
        })
        flash("Plato creado ✅", "success")
        return redirect(url_for("mis_platos"))

    return render_template("platos/form_plato.html", plato=None)

@app.route("/plato/<int:id>/editar", methods=["GET", "POST"])
@rol_requerido("restaurante")
def editar_plato(id):
    plato = json_db.buscar_por_id("platos.json", id)
    mi_rest = obtener_mi_restaurante()
    if not plato or not mi_rest or plato["restaurante_id"] != mi_rest["id"]:
        flash("No tienes permiso", "danger")
        return redirect(url_for("mis_platos"))

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        precio = request.form.get("precio", "0")
        categoria = request.form.get("categoria", "").strip()

        try:
            precio = float(precio)
        except ValueError:
            flash("Precio inválido", "danger")
            return redirect(url_for("editar_plato", id=id))

        imagen_nombre = plato["imagen"]
        archivo = request.files.get("imagen")
        if archivo and archivo.filename and archivo_permitido(archivo.filename):
            imagen_nombre = secure_filename(f"plato_{mi_rest['id']}_{archivo.filename}")
            archivo.save(os.path.join(app.config["UPLOAD_FOLDER"], imagen_nombre))

        json_db.actualizar("platos.json", id, {
            "nombre": nombre,
            "descripcion": descripcion,
            "precio": precio,
            "categoria": categoria,
            "imagen": imagen_nombre
        })
        flash("Plato actualizado ✅", "success")
        return redirect(url_for("mis_platos"))

    return render_template("platos/form_plato.html", plato=plato)

@app.route("/plato/<int:id>/toggle")
@rol_requerido("restaurante")
def toggle_plato(id):
    plato = json_db.buscar_por_id("platos.json", id)
    mi_rest = obtener_mi_restaurante()
    if not plato or not mi_rest or plato["restaurante_id"] != mi_rest["id"]:
        flash("No tienes permiso", "danger")
        return redirect(url_for("mis_platos"))
    json_db.actualizar("platos.json", id, {"disponible": not plato.get("disponible", True)})
    flash("Estado actualizado", "info")
    return redirect(url_for("mis_platos"))

@app.route("/plato/<int:id>/eliminar")
@rol_requerido("restaurante")
def eliminar_plato(id):
    plato = json_db.buscar_por_id("platos.json", id)
    mi_rest = obtener_mi_restaurante()
    if not plato or not mi_rest or plato["restaurante_id"] != mi_rest["id"]:
        flash("No tienes permiso", "danger")
        return redirect(url_for("mis_platos"))
    json_db.eliminar("platos.json", id)
    flash("Plato eliminado", "warning")
    return redirect(url_for("mis_platos"))


# ---------- CARRITO ----------
def obtener_carrito():
    """Devuelve el carrito de la sesión (lista de items)"""
    return session.get("carrito", [])

def guardar_carrito(carrito):
    session["carrito"] = carrito
    session.modified = True

def calcular_total(carrito):
    return sum(item["precio"] * item["cantidad"] for item in carrito)

@app.context_processor
def inyectar_carrito():
    """Hace que 'carrito_count' esté disponible en todos los templates"""
    carrito = obtener_carrito()
    return {"carrito_count": sum(i["cantidad"] for i in carrito)}

@app.route("/carrito/agregar/<int:plato_id>", methods=["POST"])
def agregar_carrito(plato_id):
    plato = json_db.buscar_por_id("platos.json", plato_id)
    if not plato or not plato.get("disponible"):
        flash("Plato no disponible", "danger")
        return redirect(request.referrer or url_for("lista_restaurantes"))

    carrito = obtener_carrito()

    # Validar que todo sea del mismo restaurante
    if carrito and carrito[0]["restaurante_id"] != plato["restaurante_id"]:
        flash("Tu carrito tiene platos de otro restaurante. Vacíalo primero.", "warning")
        return redirect(request.referrer or url_for("ver_carrito"))

    # Si ya está en el carrito, aumentar cantidad
    for item in carrito:
        if item["plato_id"] == plato_id:
            item["cantidad"] += 1
            guardar_carrito(carrito)
            flash(f"Se agregó otro '{plato['nombre']}' 🛒", "success")
            return redirect(request.referrer or url_for("ver_carrito"))

    # Si no, agregar nuevo
    carrito.append({
        "plato_id": plato["id"],
        "restaurante_id": plato["restaurante_id"],
        "nombre": plato["nombre"],
        "precio": plato["precio"],
        "imagen": plato.get("imagen", ""),
        "cantidad": 1
    })
    guardar_carrito(carrito)
    flash(f"'{plato['nombre']}' agregado al carrito 🛒", "success")
    return redirect(request.referrer or url_for("ver_carrito"))

@app.route("/carrito")
def ver_carrito():
    carrito = obtener_carrito()
    total = calcular_total(carrito)
    restaurante = None
    if carrito:
        restaurante = json_db.buscar_por_id("restaurantes.json", carrito[0]["restaurante_id"])
    return render_template("carrito.html", carrito=carrito, total=total, restaurante=restaurante)

@app.route("/carrito/cambiar/<int:plato_id>/<accion>")
def cambiar_cantidad(plato_id, accion):
    carrito = obtener_carrito()
    for item in carrito:
        if item["plato_id"] == plato_id:
            if accion == "mas":
                item["cantidad"] += 1
            elif accion == "menos":
                item["cantidad"] -= 1
                if item["cantidad"] <= 0:
                    carrito.remove(item)
            break
    guardar_carrito(carrito)
    return redirect(url_for("ver_carrito"))

@app.route("/carrito/eliminar/<int:plato_id>")
def eliminar_carrito(plato_id):
    carrito = [i for i in obtener_carrito() if i["plato_id"] != plato_id]
    guardar_carrito(carrito)
    flash("Item eliminado", "info")
    return redirect(url_for("ver_carrito"))

@app.route("/carrito/vaciar")
def vaciar_carrito():
    guardar_carrito([])
    flash("Carrito vaciado", "info")
    return redirect(url_for("ver_carrito"))


# ---------- PEDIDOS ----------
from datetime import datetime

ESTADOS = ["pendiente", "aceptado", "preparando", "en_camino", "entregado", "cancelado"]

@app.route("/checkout", methods=["GET", "POST"])
@rol_requerido("cliente")
def checkout():
    carrito = obtener_carrito()
    if not carrito:
        flash("Tu carrito está vacío", "warning")
        return redirect(url_for("lista_restaurantes"))

    usuario = json_db.buscar_por_id("usuarios.json", session["usuario_id"])
    total = calcular_total(carrito)
    restaurante = json_db.buscar_por_id("restaurantes.json", carrito[0]["restaurante_id"])

    if request.method == "POST":
        direccion = request.form.get("direccion", "").strip()
        metodo_pago = request.form.get("metodo_pago", "efectivo")
        notas = request.form.get("notas", "").strip()

        if not direccion:
            flash("La dirección es obligatoria", "danger")
            return redirect(url_for("checkout"))

        pedido = {
            "cliente_id": session["usuario_id"],
            "cliente_nombre": usuario["nombre"],
            "restaurante_id": carrito[0]["restaurante_id"],
            "restaurante_nombre": restaurante["nombre"],
            "items": carrito,
            "total": total,
            "direccion": direccion,
            "metodo_pago": metodo_pago,
            "notas": notas,
            "estado": "pendiente",
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "repartidor_id": None
        }
        nuevo = json_db.agregar("pedidos.json", pedido)
        guardar_carrito([])  # Vaciar carrito
        flash("¡Pedido realizado con éxito! 🎉", "success")
        return redirect(url_for("ver_pedido", id=nuevo["id"]))

    return render_template("pedidos/checkout.html",
                           carrito=carrito, total=total,
                           usuario=usuario, restaurante=restaurante)

@app.route("/mis-pedidos")
@rol_requerido("cliente")
def mis_pedidos():
    pedidos = json_db.leer("pedidos.json")
    mios = [p for p in pedidos if p.get("cliente_id") == session["usuario_id"]]
    mios.sort(key=lambda x: x["id"], reverse=True)
    return render_template("pedidos/mis_pedidos.html", pedidos=mios)

@app.route("/pedido/<int:id>")
@login_required
def ver_pedido(id):
    pedido = json_db.buscar_por_id("pedidos.json", id)
    if not pedido:
        flash("Pedido no encontrado", "danger")
        return redirect(url_for("inicio"))

    # Validar acceso
    rol = session.get("rol")
    if rol == "cliente" and pedido["cliente_id"] != session["usuario_id"]:
        flash("No tienes permiso", "danger")
        return redirect(url_for("inicio"))
    if rol == "restaurante":
        mi_rest = obtener_mi_restaurante()
        if not mi_rest or pedido["restaurante_id"] != mi_rest["id"]:
            flash("No tienes permiso", "danger")
            return redirect(url_for("inicio"))

    return render_template("pedidos/ver_pedido.html", pedido=pedido, estados=ESTADOS)

# ---------- PEDIDOS (restaurante) ----------
@app.route("/restaurante/pedidos")
@rol_requerido("restaurante")
def pedidos_restaurante():
    mi_rest = obtener_mi_restaurante()
    if not mi_rest:
        flash("Primero crea tu restaurante", "warning")
        return redirect(url_for("mi_restaurante"))
    pedidos = json_db.leer("pedidos.json")
    mios = [p for p in pedidos if p.get("restaurante_id") == mi_rest["id"]]
    mios.sort(key=lambda x: x["id"], reverse=True)
    return render_template("pedidos/pedidos_restaurante.html", pedidos=mios)

@app.route("/pedido/<int:id>/estado/<nuevo_estado>")
@login_required
def cambiar_estado(id, nuevo_estado):
    if nuevo_estado not in ESTADOS:
        flash("Estado inválido", "danger")
        return redirect(url_for("ver_pedido", id=id))

    pedido = json_db.buscar_por_id("pedidos.json", id)
    if not pedido:
        flash("Pedido no encontrado", "danger")
        return redirect(url_for("inicio"))

    rol = session.get("rol")

    # Restaurante: puede cambiar a aceptado, preparando, cancelado
    if rol == "restaurante":
        mi_rest = obtener_mi_restaurante()
        if not mi_rest or pedido["restaurante_id"] != mi_rest["id"]:
            flash("No tienes permiso", "danger")
            return redirect(url_for("inicio"))
        if nuevo_estado not in ["aceptado", "preparando", "cancelado"]:
            flash("Estado no permitido para restaurante", "danger")
            return redirect(url_for("ver_pedido", id=id))

    # Cliente: solo puede cancelar si está pendiente
    elif rol == "cliente":
        if pedido["cliente_id"] != session["usuario_id"]:
            flash("No tienes permiso", "danger")
            return redirect(url_for("inicio"))
        if nuevo_estado != "cancelado" or pedido["estado"] != "pendiente":
            flash("No puedes cambiar este pedido", "danger")
            return redirect(url_for("ver_pedido", id=id))

    json_db.actualizar("pedidos.json", id, {"estado": nuevo_estado})
    flash(f"Estado actualizado a: {nuevo_estado}", "success")
    return redirect(url_for("ver_pedido", id=id))


# ---------- REPARTIDORES ----------
@app.route("/repartidor/disponibles")
@rol_requerido("repartidor")
def pedidos_disponibles():
    """Pedidos listos para recoger (estado 'preparando' y sin repartidor)"""
    pedidos = json_db.leer("pedidos.json")
    disponibles = [p for p in pedidos
                   if p.get("estado") == "preparando" and not p.get("repartidor_id")]
    disponibles.sort(key=lambda x: x["id"])
    return render_template("repartidor/disponibles.html", pedidos=disponibles)

@app.route("/repartidor/mis-entregas")
@rol_requerido("repartidor")
def mis_entregas():
    """Pedidos asignados al repartidor logueado"""
    pedidos = json_db.leer("pedidos.json")
    mios = [p for p in pedidos if p.get("repartidor_id") == session["usuario_id"]]
    mios.sort(key=lambda x: x["id"], reverse=True)
    activos = [p for p in mios if p["estado"] == "en_camino"]
    historial = [p for p in mios if p["estado"] in ["entregado", "cancelado"]]
    return render_template("repartidor/mis_entregas.html",
                           activos=activos, historial=historial)

@app.route("/repartidor/tomar/<int:id>")
@rol_requerido("repartidor")
def tomar_pedido(id):
    pedido = json_db.buscar_por_id("pedidos.json", id)
    if not pedido:
        flash("Pedido no encontrado", "danger")
        return redirect(url_for("pedidos_disponibles"))
    if pedido.get("repartidor_id"):
        flash("Otro repartidor ya tomó este pedido", "warning")
        return redirect(url_for("pedidos_disponibles"))
    if pedido["estado"] != "preparando":
        flash("Este pedido ya no está disponible", "warning")
        return redirect(url_for("pedidos_disponibles"))

    usuario = json_db.buscar_por_id("usuarios.json", session["usuario_id"])
    json_db.actualizar("pedidos.json", id, {
        "repartidor_id": session["usuario_id"],
        "repartidor_nombre": usuario["nombre"],
        "estado": "en_camino"
    })
    flash("¡Pedido tomado! Ya está en camino 🛵", "success")
    return redirect(url_for("mis_entregas"))

@app.route("/repartidor/entregar/<int:id>")
@rol_requerido("repartidor")
def marcar_entregado(id):
    pedido = json_db.buscar_por_id("pedidos.json", id)
    if not pedido or pedido.get("repartidor_id") != session["usuario_id"]:
        flash("No tienes permiso", "danger")
        return redirect(url_for("mis_entregas"))
    json_db.actualizar("pedidos.json", id, {"estado": "entregado"})
    flash("¡Pedido entregado! ✅", "success")
    return redirect(url_for("mis_entregas"))

# ---------- CALIFICACIONES ----------
def promedio_restaurante(restaurante_id):
    """Calcula el promedio de estrellas y cantidad de reseñas"""
    califs = json_db.leer("calificaciones.json")
    del_rest = [c for c in califs if c.get("restaurante_id") == restaurante_id]
    if not del_rest:
        return {"promedio": 0, "total": 0}
    promedio = sum(c["estrellas"] for c in del_rest) / len(del_rest)
    return {"promedio": round(promedio, 1), "total": len(del_rest)}

@app.context_processor
def inyectar_helpers():
    return {"promedio_restaurante": promedio_restaurante}

@app.route("/calificar/<int:pedido_id>", methods=["GET", "POST"])
@rol_requerido("cliente")
def calificar(pedido_id):
    pedido = json_db.buscar_por_id("pedidos.json", pedido_id)
    if not pedido or pedido["cliente_id"] != session["usuario_id"]:
        flash("No tienes permiso", "danger")
        return redirect(url_for("mis_pedidos"))
    if pedido["estado"] != "entregado":
        flash("Solo puedes calificar pedidos entregados", "warning")
        return redirect(url_for("ver_pedido", id=pedido_id))

    # Verificar si ya calificó
    califs = json_db.leer("calificaciones.json")
    ya_calif = next((c for c in califs if c.get("pedido_id") == pedido_id), None)
    if ya_calif:
        flash("Ya calificaste este pedido", "info")
        return redirect(url_for("ver_pedido", id=pedido_id))

    if request.method == "POST":
        try:
            estrellas = int(request.form.get("estrellas", 0))
        except ValueError:
            estrellas = 0
        comentario = request.form.get("comentario", "").strip()

        if estrellas < 1 or estrellas > 5:
            flash("Debes seleccionar entre 1 y 5 estrellas", "danger")
            return redirect(url_for("calificar", pedido_id=pedido_id))

        json_db.agregar("calificaciones.json", {
            "pedido_id": pedido_id,
            "cliente_id": session["usuario_id"],
            "cliente_nombre": pedido["cliente_nombre"],
            "restaurante_id": pedido["restaurante_id"],
            "estrellas": estrellas,
            "comentario": comentario,
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")
        })
        flash("¡Gracias por tu calificación! ⭐", "success")
        return redirect(url_for("ver_pedido", id=pedido_id))

    return render_template("calificar.html", pedido=pedido)

@app.route("/restaurante/<int:id>/resenas")
def ver_resenas(id):
    restaurante = json_db.buscar_por_id("restaurantes.json", id)
    if not restaurante:
        flash("Restaurante no encontrado", "danger")
        return redirect(url_for("lista_restaurantes"))
    califs = json_db.leer("calificaciones.json")
    resenas = [c for c in califs if c.get("restaurante_id") == id]
    resenas.sort(key=lambda x: x["id"], reverse=True)
    stats = promedio_restaurante(id)
    return render_template("resenas.html", restaurante=restaurante,
                           resenas=resenas, stats=stats)
    
# ---------- ADMIN: DASHBOARD ----------
from collections import Counter

@app.route("/admin")
@rol_requerido("admin")
def admin_dashboard():
    usuarios = json_db.leer("usuarios.json")
    restaurantes = json_db.leer("restaurantes.json")
    pedidos = json_db.leer("pedidos.json")
    califs = json_db.leer("calificaciones.json")

    hoy = datetime.now().strftime("%Y-%m-%d")
    pedidos_hoy = [p for p in pedidos if p.get("fecha", "").startswith(hoy)]
    entregados = [p for p in pedidos if p.get("estado") == "entregado"]
    ingresos_total = sum(p["total"] for p in entregados)
    ingresos_hoy = sum(p["total"] for p in pedidos_hoy if p["estado"] == "entregado")

    # Pedidos por día (últimos 7 días)
    from datetime import timedelta
    dias = []
    valores_dia = []
    for i in range(6, -1, -1):
        fecha = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        dias.append(fecha[5:])  # MM-DD
        valores_dia.append(len([p for p in pedidos if p.get("fecha", "").startswith(fecha)]))

    # Top 5 restaurantes por ventas
    ventas_rest = Counter()
    for p in entregados:
        ventas_rest[p["restaurante_nombre"]] += p["total"]
    top_rest = ventas_rest.most_common(5)
    top_nombres = [r[0] for r in top_rest]
    top_montos = [round(r[1], 2) for r in top_rest]

    # Estados de pedidos
    estados_count = Counter(p.get("estado") for p in pedidos)

    stats = {
        "usuarios": len(usuarios),
        "clientes": len([u for u in usuarios if u.get("rol") == "cliente"]),
        "restaurantes_total": len(restaurantes),
        "restaurantes_aprobados": len([r for r in restaurantes if r.get("aprobado")]),
        "restaurantes_pendientes": len([r for r in restaurantes if not r.get("aprobado")]),
        "repartidores": len([u for u in usuarios if u.get("rol") == "repartidor"]),
        "pedidos_total": len(pedidos),
        "pedidos_hoy": len(pedidos_hoy),
        "ingresos_total": round(ingresos_total, 2),
        "ingresos_hoy": round(ingresos_hoy, 2),
        "calificaciones": len(califs)
    }

    return render_template("admin/dashboard.html",
                           stats=stats,
                           dias=dias, valores_dia=valores_dia,
                           top_nombres=top_nombres, top_montos=top_montos,
                           estados_count=dict(estados_count))

@app.route("/admin/usuarios")
@rol_requerido("admin")
def admin_usuarios():
    usuarios = json_db.leer("usuarios.json")
    return render_template("admin/usuarios.html", usuarios=usuarios)

@app.route("/admin/usuario/<int:id>/toggle")
@rol_requerido("admin")
def toggle_usuario(id):
    usuario = json_db.buscar_por_id("usuarios.json", id)
    if not usuario:
        flash("Usuario no encontrado", "danger")
        return redirect(url_for("admin_usuarios"))
    if usuario["id"] == session["usuario_id"]:
        flash("No puedes desactivarte a ti mismo", "warning")
        return redirect(url_for("admin_usuarios"))
    json_db.actualizar("usuarios.json", id, {"activo": not usuario.get("activo", True)})
    flash("Estado del usuario actualizado", "info")
    return redirect(url_for("admin_usuarios"))

@app.route("/admin/pedidos")
@rol_requerido("admin")
def admin_pedidos():
    pedidos = json_db.leer("pedidos.json")
    pedidos.sort(key=lambda x: x["id"], reverse=True)
    return render_template("admin/pedidos.html", pedidos=pedidos)


# ---------- BÚSQUEDA ----------
@app.route("/buscar")
def buscar():
    q = request.args.get("q", "").strip().lower()
    restaurantes_result = []
    platos_result = []

    if q:
        restaurantes = json_db.leer("restaurantes.json")
        restaurantes_result = [r for r in restaurantes
                               if r.get("activo") and r.get("aprobado")
                               and (q in r["nombre"].lower()
                                    or q in r.get("descripcion", "").lower()
                                    or q in r.get("categoria", "").lower())]

        platos = json_db.leer("platos.json")
        platos_result = [p for p in platos
                         if p.get("disponible")
                         and (q in p["nombre"].lower()
                              or q in p.get("descripcion", "").lower())]
        # Agregar nombre del restaurante a cada plato
        for p in platos_result:
            rest = json_db.buscar_por_id("restaurantes.json", p["restaurante_id"])
            p["restaurante_nombre"] = rest["nombre"] if rest else ""

    return render_template("buscar.html", q=q,
                           restaurantes=restaurantes_result,
                           platos=platos_result)

# ---------- BOLETA PDF ----------
@app.route("/pedido/<int:id>/boleta")
@login_required
def boleta_pdf(id):
    pedido = json_db.buscar_por_id("pedidos.json", id)
    if not pedido:
        flash("Pedido no encontrado", "danger")
        return redirect(url_for("inicio"))

    # Validar acceso
    rol = session.get("rol")
    if rol == "cliente" and pedido["cliente_id"] != session["usuario_id"]:
        flash("No tienes permiso", "danger")
        return redirect(url_for("inicio"))

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, "MiDelivery - Boleta de venta", ln=True, align="C")
    pdf.ln(5)

    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 7, f"Pedido N°: {pedido['id']}", ln=True)
    pdf.cell(0, 7, f"Fecha: {pedido['fecha']}", ln=True)
    pdf.cell(0, 7, f"Cliente: {pedido['cliente_nombre']}", ln=True)
    pdf.cell(0, 7, f"Restaurante: {pedido['restaurante_nombre']}", ln=True)
    pdf.cell(0, 7, f"Direccion: {pedido['direccion']}", ln=True)
    pdf.cell(0, 7, f"Metodo de pago: {pedido['metodo_pago']}", ln=True)
    pdf.ln(5)

    # Tabla
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_fill_color(220, 53, 69)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(20, 8, "Cant.", border=1, fill=True)
    pdf.cell(100, 8, "Producto", border=1, fill=True)
    pdf.cell(30, 8, "P. Unit", border=1, fill=True, align="R")
    pdf.cell(30, 8, "Subtotal", border=1, fill=True, align="R")
    pdf.ln()

    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 10)
    for item in pedido["items"]:
        pdf.cell(20, 8, str(item["cantidad"]), border=1, align="C")
        pdf.cell(100, 8, item["nombre"][:50], border=1)
        pdf.cell(30, 8, f"S/ {item['precio']:.2f}", border=1, align="R")
        pdf.cell(30, 8, f"S/ {item['precio']*item['cantidad']:.2f}", border=1, align="R")
        pdf.ln()

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(150, 10, "TOTAL", border=1, align="R")
    pdf.cell(30, 10, f"S/ {pedido['total']:.2f}", border=1, align="R")
    pdf.ln(15)

    if pedido.get("notas"):
        pdf.set_font("Helvetica", "I", 10)
        pdf.multi_cell(0, 6, f"Notas: {pedido['notas']}")

    pdf.ln(10)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, "Gracias por tu compra - MiDelivery", ln=True, align="C")

    # Generar PDF en memoria
    pdf_bytes = bytes(pdf.output())
    return send_file(io.BytesIO(pdf_bytes),
                     mimetype="application/pdf",
                     download_name=f"boleta_pedido_{pedido['id']}.pdf")
    
if __name__ == "__main__":
    app.run(debug=True)