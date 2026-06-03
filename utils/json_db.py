import json
import os

DATA_DIR = "data"

def leer(archivo):
    """Lee un archivo JSON y devuelve la lista de datos"""
    ruta = os.path.join(DATA_DIR, archivo)
    if not os.path.exists(ruta):
        return []
    with open(ruta, "r", encoding="utf-8") as f:
        return json.load(f)

def escribir(archivo, datos):
    """Sobrescribe el archivo JSON con la lista de datos"""
    ruta = os.path.join(DATA_DIR, archivo)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=4, ensure_ascii=False)

def agregar(archivo, item):
    """Agrega un nuevo item generando ID automáticamente"""
    datos = leer(archivo)
    nuevo_id = max([d["id"] for d in datos], default=0) + 1
    item["id"] = nuevo_id
    datos.append(item)
    escribir(archivo, datos)
    return item

def buscar_por_id(archivo, id):
    """Busca un item por su ID"""
    datos = leer(archivo)
    for item in datos:
        if item["id"] == id:
            return item
    return None

def actualizar(archivo, id, nuevos_datos):
    """Actualiza un item existente"""
    datos = leer(archivo)
    for i, item in enumerate(datos):
        if item["id"] == id:
            datos[i].update(nuevos_datos)
            escribir(archivo, datos)
            return datos[i]
    return None

def eliminar(archivo, id):
    """Elimina un item por su ID"""
    datos = leer(archivo)
    datos = [d for d in datos if d["id"] != id]
    escribir(archivo, datos)