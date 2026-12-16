#!/usr/bin/env python3
"""Root 0.2 - lenguaje para crear páginas y sitios web con solo código.

Compilador: lee archivos .root y genera un sitio web (HTML + CSS).
Uso:
    python root.py run archivo.root       -> compila y abre un servidor local
    python root.py build archivo.root     -> genera la carpeta archivo_web/
    python root.py build archivo.root -o carpeta
    python root.py check archivo.root     -> solo revisa errores
    python root.py nuevo nombre           -> crea nombre.root de ejemplo
"""
import functools
import html
import http.server
import json
import os
import re
import shutil
import socketserver
import sys
import unicodedata
import urllib.parse
import webbrowser

VERSION = "0.2.0"


class RootError(Exception):
    pass


COLORES = {
    "rojo": "#e53935", "azul": "#1e88e5", "verde": "#43a047",
    "amarillo": "#fdd835", "naranja": "#fb8c00", "morado": "#8e24aa",
    "rosa": "#ec407a", "negro": "#111111", "blanco": "#ffffff",
    "gris": "#9e9e9e", "celeste": "#4fc3f7", "cafe": "#6d4c41",
    "transparente": "transparent",
}


def color(v):
    v = v.strip()
    return COLORES.get(v.lower(), v)


def px(v):
    v = v.strip()
    return v + "px" if re.fullmatch(r"\d+(\.\d+)?", v) else v


def fmt(v):
    if isinstance(v, bool):
        return "verdadero" if v else "falso"
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    if isinstance(v, list):
        return ", ".join(fmt(x) for x in v)
    return str(v)


def slug(t):
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-") or "pagina"


# ---------------------------------------------------------------- lectura

class Nodo:
    def __init__(self, indent, text, linea):
        self.indent = indent
        self.text = text
        self.linea = linea
        self.hijos = []


def leer_nodos(src):
    raiz = Nodo(-1, "", 0)
    pila = [raiz]
    for n, crudo in enumerate(src.splitlines(), 1):
        limpio = crudo.strip()
        if not limpio or limpio.startswith("//"):
            continue
        espacios = crudo[: len(crudo) - len(crudo.lstrip())]
        if "\t" in espacios:
            raise RootError(f"línea {n}: usa espacios, no tabulaciones")
        nodo = Nodo(len(espacios), limpio, n)
        while pila[-1].indent >= nodo.indent:
            pila.pop()
        pila[-1].hijos.append(nodo)
        pila.append(nodo)
    return raiz


def partir(texto):
    partes = texto.split(None, 1)
    return partes[0], (partes[1] if len(partes) > 1 else "")


# ------------------------------------------------------------ expresiones

TOKEN = re.compile(
    r'\s*(?:(?P<num>\d+(?:\.\d+)?)'
    r'|"(?P<str>(?:[^"\\]|\\.)*)"'
    r'|(?P<id>[^\W\d]\w*)'
    r'|(?P<op>==|!=|<=|>=|[-+*/<>()\[\],]))'
)


def tokenizar(texto, linea):
    toks, pos = [], 0
    texto = texto.rstrip()
    while pos < len(texto):
        m = TOKEN.match(texto, pos)
        if not m or m.end() == pos:
            raise RootError(f"línea {linea}: no entiendo '{texto[pos:].strip()}'")
        pos = m.end()
        if m.group("num") is not None:
            toks.append(("num", float(m.group("num"))))
        elif m.group("str") is not None:
            s = re.sub(r"\\(.)", lambda k: "\n" if k.group(1) == "n" else k.group(1), m.group("str"))
            toks.append(("str", s))
        elif m.group("id") is not None:
            toks.append(("id", m.group("id")))
        else:
            toks.append(("op", m.group("op")))
    return toks


def verdad(v):
    return bool(v) and v != 0


class Expr:
    def __init__(self, toks, env, linea):
        self.t, self.env, self.linea, self.i = toks, env, linea, 0

    def fin(self):
        return self.i >= len(self.t)

    def peek(self):
        return None if self.fin() else self.t[self.i]

    def es_op(self, *ops):
        p = self.peek()
        return p is not None and p[0] == "op" and p[1] in ops

    def es_id(self, *ids):
        p = self.peek()
        return p is not None and p[0] == "id" and p[1] in ids

    def err(self, msg):
        raise RootError(f"línea {self.linea}: {msg}")

    def expr(self):
        a = self.comparacion()
        while self.es_id("y", "o"):
            op = self.t[self.i][1]
            self.i += 1
            b = self.comparacion()
            a = (verdad(a) and verdad(b)) if op == "y" else (verdad(a) or verdad(b))
        return a

    def comparacion(self):
        a = self.suma()
        while self.es_op("==", "!=", "<", "<=", ">", ">="):
            op = self.t[self.i][1]
            self.i += 1
            b = self.suma()
            if op in ("==", "!="):
                r = a == b
                a = r if op == "==" else not r
            else:
                if type(a) != type(b) or isinstance(a, (bool, list)):
                    self.err("no se pueden comparar esos valores")
                a = {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
        return a

    def suma(self):
        a = self.termino()
        while self.es_op("+", "-"):
            op = self.t[self.i][1]
            self.i += 1
            b = self.termino()
            if op == "+":
                if isinstance(a, str) or isinstance(b, str):
                    a = fmt(a) + fmt(b)
                else:
                    a = self.num(a) + self.num(b)
            else:
                a = self.num(a) - self.num(b)
        return a

    def termino(self):
        a = self.unario()
        while self.es_op("*", "/"):
            op = self.t[self.i][1]
            self.i += 1
            b = self.unario()
            if op == "*":
                a = self.num(a) * self.num(b)
            else:
                if self.num(b) == 0:
                    self.err("no se puede dividir entre 0")
                a = self.num(a) / self.num(b)
        return a

    def unario(self):
        if self.es_op("-"):
            self.i += 1
            return -self.num(self.unario())
        return self.atomo()

    def atomo(self):
        p = self.peek()
        if p is None:
            self.err("falta un valor")
        self.i += 1
        tipo, val = p
        if tipo in ("num", "str"):
            return val
        if tipo == "id":
            if val == "verdadero":
                return True
            if val == "falso":
                return False
            if val == "no":
                return not verdad(self.unario())
            if val not in self.env:
                self.err(f"la variable '{val}' no existe")
            return self.env[val]
        if val == "(":
            v = self.expr()
            if not self.es_op(")"):
                self.err("falta cerrar el paréntesis )")
            self.i += 1
            return v
        if val == "[":
            items = []
            while not self.es_op("]"):
                if self.fin():
                    self.err("falta cerrar el corchete ]")
                items.append(self.expr())
                if self.es_op(","):
                    self.i += 1
            self.i += 1
            return items
        self.err(f"no esperaba '{val}'")

    def num(self, v):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            self.err("esa operación solo funciona con números")
        return v


# --------------------------------------------------------------- compilador

def _borde(v):
    p = v.split()
    return f"border:{px(p[0])} solid {color(p[1])}" if len(p) > 1 else f"border:2px solid {color(v)}"


def _degradado(v):
    cs = [color(x) for x in v.split()]
    if len(cs) < 2:
        raise RootError("degradado necesita 2 colores, ej: degradado rosa morado")
    return f"background:linear-gradient(135deg,{','.join(cs)})"


ALINEAR = {"izquierda": "left", "centro": "center", "derecha": "right"}
DISTRIBUIR = {"inicio": "flex-start", "fin": "flex-end", "centro": "center",
              "entre": "space-between", "alrededor": "space-around"}

PROPS = {
    "fondo": lambda v: f"background:{color(v)}",
    "color": lambda v: f"color:{color(v)}",
    "tamano": lambda v: f"font-size:{px(v)}",
    "ancho": lambda v: f"width:{px(v)}",
    "ancho_max": lambda v: f"max-width:{px(v)}",
    "alto": lambda v: f"height:{px(v)}",
    "alto_min": lambda v: f"min-height:{px(v)}",
    "redondo": lambda v: f"border-radius:{px(v)}",
    "espacio": lambda v: f"padding:{px(v)}",
    "margen": lambda v: f"margin:{px(v)}",
    "separacion": lambda v: f"gap:{px(v)}",
    "borde": _borde,
    "fuente": lambda v: f"font-family:{v}",
    "degradado": _degradado,
    "opacidad": lambda v: f"opacity:{v}",
    "alinear": lambda v: f"text-align:{ALINEAR.get(v, v)}",
    "distribuir": lambda v: f"justify-content:{DISTRIBUIR.get(v, v)}",
    "fondo_imagen": lambda v: f"background-image:url('{v}');background-size:cover;background-position:center",
}
FLAGS = {
    "negrita": "font-weight:bold",
    "cursiva": "font-style:italic",
    "subrayado": "text-decoration:underline",
    "centrar": "text-align:center",
    "sombra": "box-shadow:0 4px 14px rgba(0,0,0,.3)",
    "margen_auto": "margin-left:auto;margin-right:auto",
    "fijo_arriba": "position:sticky;top:0;z-index:10",
    "redondo_total": "border-radius:999px",
    "oculto": "display:none",
}
ATRIBUTOS = {"tipo": "type", "nombre": "name", "valor": "value"}
BANDERAS_ATTR = {"requerido": "required", "nuevo": None}
META = ("icono", "descripcion", "idioma", "fuente_google")
EVENTOS = {"al_tocar": "onclick", "al_escribir": "oninput", "al_cambiar": "onchange"}

# kw: (etiqueta HTML, tipo de argumentos, clase por defecto)
ELEMENTOS = {
    "titulo": ("h1", "texto", ""), "subtitulo": ("h2", "texto", ""),
    "titulo3": ("h3", "texto", ""), "texto": ("p", "texto", ""),
    "boton": ("button", "texto", ""), "enlace": ("a", "enlace", ""),
    "imagen": ("img", "imagen", ""), "entrada": ("input", "entrada", ""),
    "areatexto": ("textarea", "entrada", ""), "seleccion": ("select", "caja", ""),
    "opcion": ("option", "texto", ""), "casilla": ("label", "casilla", ""),
    "caja": ("div", "caja", ""), "fila": ("div", "caja", "r-fila"),
    "columna": ("div", "caja", "r-columna"), "tarjeta": ("div", "caja", "r-tarjeta"),
    "seccion": ("section", "caja", ""), "cabecera": ("header", "caja", ""),
    "pie": ("footer", "caja", ""), "menu": ("nav", "caja", "r-menu"),
    "lista": ("ul", "caja", ""), "numerada": ("ol", "caja", ""),
    "item": ("li", "texto", ""), "tabla": ("table", "caja", ""),
    "renglon": ("tr", "caja", ""), "celda": ("td", "texto", ""),
    "encabezado": ("th", "texto", ""), "codigo": ("pre", "texto", ""),
    "video": ("video", "media", ""), "audio": ("audio", "media", ""),
    "incrustar": ("iframe", "incrustar", ""), "formulario": ("form", "formulario", ""),
    "linea": ("hr", "vacio", ""), "salto": ("br", "vacio", ""),
}
VACIOS = {"img", "input", "hr", "br"}
RESERVADAS = set(ELEMENTOS) | set(PROPS) | set(FLAGS) | set(ATRIBUTOS) | set(META) | set(EVENTOS) | {
    "hacer", "repetir", "si", "sino", "para", "id", "contenido", "al_pasar", "en_celular",
    "pagina", "componente", "estilo", "usar", "requerido", "nuevo"}

BASE_CSS = (
    "*{box-sizing:border-box}"
    "body{font-family:system-ui,sans-serif;margin:0;padding:16px;line-height:1.5}"
    "img,video,iframe{max-width:100%}iframe{width:100%;border:0;min-height:300px}"
    "a{color:#ec407a}"
    "button{font-size:1rem;padding:10px 18px;border:0;border-radius:8px;"
    "background:#8e24aa;color:#fff;cursor:pointer}"
    "input,textarea,select{font-size:1rem;padding:10px;border:1px solid #bbb;border-radius:8px;font-family:inherit}"
    "table{border-collapse:collapse}td,th{padding:8px 12px;border:1px solid rgba(128,128,128,.4)}"
    "pre{background:rgba(128,128,128,.15);padding:12px;border-radius:8px;overflow:auto}"
    ".r-fila{display:flex;flex-wrap:wrap;gap:12px}"
    ".r-columna{display:flex;flex-direction:column;gap:12px}"
    ".r-tarjeta{padding:16px;border-radius:12px;box-shadow:0 2px 10px rgba(0,0,0,.2);"
    "background:rgba(255,255,255,.07)}"
    ".r-menu{display:flex;flex-wrap:wrap;gap:16px;align-items:center}"
)


def nuevo_el(meta=False):
    el = {"style": [], "attrs": {}, "eventos": {}, "clases": [], "hover": [], "movil": []}
    if meta:
        el["meta"] = {}
    return el


class Compilador:
    def __init__(self):
        self.componentes = {}
        self.css_global = []
        self.css = []
        self.cont = 0
        self.prof = 0

    # -- valores
    def args(self, resto, env, linea):
        if not resto.strip():
            return []
        e = Expr(tokenizar(resto, linea), env, linea)
        valores = []
        while not e.fin():
            valores.append(e.expr())
        return valores

    def un_valor(self, resto, env, linea, que):
        v = self.args(resto, env, linea)
        if len(v) != 1:
            raise RootError(f"línea {linea}: {que}")
        return v[0]

    # -- estilos
    def prop(self, n, kw, resto, env, destino):
        if kw in FLAGS:
            destino.append(FLAGS[kw])
            return True
        if kw in PROPS:
            val = resto.strip()
            if not val:
                raise RootError(f"línea {n.linea}: '{kw}' necesita un valor")
            if len(val) >= 2 and val[0] == val[-1] == '"':
                val = val[1:-1]
            elif val in env:
                val = fmt(env[val])
            destino.append(PROPS[kw](val))
            return True
        return False

    def estilos_hijos(self, nodos, env, normal, hover, movil):
        for h in nodos:
            k, r = partir(h.text)
            if k == "al_pasar":
                self.estilos_hijos(h.hijos, env, hover, hover, movil)
            elif k == "en_celular":
                self.estilos_hijos(h.hijos, env, movil, hover, movil)
            elif not self.prop(h, k, r, env, normal):
                raise RootError(f"línea {h.linea}: '{k}' no es un estilo")

    # -- bloques
    def bloque(self, nodos, env, el):
        partes = []
        i = 0
        while i < len(nodos):
            n = nodos[i]
            kw, resto = partir(n.text)
            if kw == "hacer":
                m = re.match(r"^([^\W\d]\w*)\s*=\s*(.+)$", resto)
                if not m:
                    raise RootError(f"línea {n.linea}: usa  hacer nombre = valor")
                env[m.group(1)] = self.un_valor(m.group(2), env, n.linea, "falta o sobra un valor")
            elif kw == "repetir":
                m = re.match(r"^(.+?)\s+veces(?:\s+como\s+([^\W\d]\w*))?$", resto)
                if not m:
                    raise RootError(f"línea {n.linea}: usa  repetir 3 veces  o  repetir 3 veces como i")
                v = self.un_valor(m.group(1), env, n.linea, "repetir necesita un número")
                if isinstance(v, (str, bool, list)):
                    raise RootError(f"línea {n.linea}: repetir necesita un número")
                if v > 10000:
                    raise RootError(f"línea {n.linea}: máximo 10000 repeticiones")
                for k in range(int(v)):
                    if m.group(2):
                        env[m.group(2)] = k + 1
                    partes.append(self.bloque(n.hijos, env, el))
            elif kw == "para":
                m = re.match(r"^cada\s+([^\W\d]\w*)\s+en\s+(.+)$", resto)
                if not m:
                    raise RootError(f"línea {n.linea}: usa  para cada x en lista")
                v = self.un_valor(m.group(2), env, n.linea, "falta la lista")
                if not isinstance(v, list):
                    raise RootError(f"línea {n.linea}: después de 'en' debe ir una lista, ej: [1, 2, 3]")
                for x in v:
                    env[m.group(1)] = x
                    partes.append(self.bloque(n.hijos, env, el))
            elif kw == "si":
                v = self.un_valor(resto, env, n.linea, "la condición no se entiende")
                sino = None
                if i + 1 < len(nodos) and nodos[i + 1].text == "sino":
                    sino = nodos[i + 1]
                    i += 1
                if verdad(v):
                    partes.append(self.bloque(n.hijos, env, el))
                elif sino:
                    partes.append(self.bloque(sino.hijos, env, el))
            elif kw == "sino":
                raise RootError(f"línea {n.linea}: 'sino' va justo después de un 'si'")
            elif kw == "al_pasar":
                self.estilos_hijos(n.hijos, env, el["hover"], el["hover"], el["movil"])
            elif kw == "en_celular":
                self.estilos_hijos(n.hijos, env, el["movil"], el["hover"], el["movil"])
            elif self.prop(n, kw, resto, env, el["style"]):
                pass
            elif kw == "id":
                el["attrs"]["id"] = fmt(self.un_valor(resto, env, n.linea, "usa  id \"nombre\""))
            elif kw in ATRIBUTOS:
                el["attrs"][ATRIBUTOS[kw]] = fmt(self.un_valor(resto, env, n.linea, f'usa  {kw} "valor"'))
            elif kw in BANDERAS_ATTR:
                if kw == "nuevo":
                    el["attrs"]["target"] = "_blank"
                    el["attrs"]["rel"] = "noopener"
                else:
                    el["attrs"][BANDERAS_ATTR[kw]] = None
            elif kw in META:
                if "meta" not in el:
                    raise RootError(f"línea {n.linea}: '{kw}' solo va directo dentro de la página")
                el["meta"][kw] = fmt(self.un_valor(resto, env, n.linea, f'usa  {kw} "valor"'))
            elif kw in EVENTOS:
                el["eventos"][EVENTOS[kw]] = self.acciones(n.hijos, env)
            elif kw == "contenido":
                partes.append(env.get("__contenido__", ""))
            elif kw in ELEMENTOS:
                partes.append(self.elemento(n, kw, resto, env))
            elif kw in self.componentes:
                partes.append(self.llamar(n, kw, resto, env, el))
            else:
                raise RootError(f"línea {n.linea}: no conozco '{kw}'")
            i += 1
        return "".join(partes)

    def llamar(self, n, kw, resto, env, el):
        params, nodos = self.componentes[kw]
        args = self.args(resto, env, n.linea)
        if len(args) != len(params):
            raise RootError(f"línea {n.linea}: '{kw}' necesita {len(params)} valores y le diste {len(args)}")
        self.prof += 1
        if self.prof > 30:
            raise RootError(f"línea {n.linea}: componentes dentro de componentes sin fin")
        contenido = self.bloque(n.hijos, env, nuevo_el())
        sub = dict(env)
        sub.update(zip(params, args))
        sub["__contenido__"] = contenido
        res = self.bloque(nodos, sub, el)
        self.prof -= 1
        return res

    def atributos(self, el):
        out = ""
        clases = list(el["clases"])
        if el["hover"] or el["movil"]:
            self.cont += 1
            c = f"r{self.cont}"
            clases.append(c)
            if el["hover"]:
                self.css.append(f".{c}:hover{{{';'.join(el['hover'])}}}")
            if el["movil"]:
                self.css.append(f"@media(max-width:600px){{.{c}{{{';'.join(el['movil'])}}}}}")
        if clases:
            out += f' class="{" ".join(clases)}"'
        if el["style"]:
            out += f' style="{html.escape(";".join(el["style"]), quote=True)}"'
        for ev, js in el["eventos"].items():
            out += f' {ev}="{html.escape(js, quote=True)}"'
        for k, v in el["attrs"].items():
            out += f" {k}" if v is None else f' {k}="{html.escape(v, quote=True)}"'
        return out

    def elemento(self, n, kw, resto, env):
        tag, kind, clase = ELEMENTOS[kw]
        args = self.args(resto, env, n.linea)
        el = nuevo_el()
        if clase:
            el["clases"].append(clase)
        inner = self.bloque(n.hijos, env, el)
        texto = ""
        if kind == "enlace":
            if len(args) < 2:
                raise RootError(f'línea {n.linea}: usa  enlace "texto" "https://..."')
            texto = fmt(args[0])
            el["attrs"]["href"] = fmt(args[1])
        elif kind == "imagen":
            if not args:
                raise RootError(f'línea {n.linea}: usa  imagen "foto.png"')
            el["attrs"]["src"] = fmt(args[0])
            el["attrs"]["alt"] = fmt(args[1]) if len(args) > 1 else ""
        elif kind == "entrada":
            if args:
                el["attrs"]["placeholder"] = fmt(args[0])
        elif kind == "media":
            if not args:
                raise RootError(f'línea {n.linea}: usa  {kw} "archivo"')
            el["attrs"]["src"] = fmt(args[0])
            el["attrs"]["controls"] = None
        elif kind == "incrustar":
            if not args:
                raise RootError(f'línea {n.linea}: usa  incrustar "https://..."')
            el["attrs"]["src"] = fmt(args[0])
        elif kind == "formulario":
            if args:
                el["attrs"]["action"] = fmt(args[0])
            el["attrs"]["method"] = "post"
        elif kind == "casilla":
            texto = fmt(args[0]) if args else ""
            return f'<label{self.atributos(el)}><input type="checkbox"> {html.escape(texto)}{inner}</label>'
        elif args:
            texto = fmt(args[0])
        attrs = self.atributos(el)
        if tag in VACIOS:
            return f"<{tag}{attrs}>"
        return f"<{tag}{attrs}>{html.escape(texto).replace(chr(10), '<br>')}{inner}</{tag}>"

    def acciones(self, nodos, env):
        js = []
        cuantos = {"mostrar": 1, "avisar": 1, "ir": 1, "cambiar": 2, "ocultar": 1,
                   "aparecer": 1, "alternar": 1, "sumar": 2, "fondo_de": 2,
                   "color_de": 2, "copiar": 2}
        for n in nodos:
            kw, resto = partir(n.text)
            if kw not in cuantos:
                raise RootError(f"línea {n.linea}: acción '{kw}' desconocida. Usa: " + ", ".join(cuantos))
            a = self.args(resto, env, n.linea)
            if len(a) < cuantos[kw]:
                raise RootError(f"línea {n.linea}: a '{kw}' le faltan valores")
            e = lambda x: f"document.getElementById({json.dumps(fmt(x))})"
            if kw in ("mostrar", "avisar"):
                js.append(f"alert({json.dumps(fmt(a[0]))})")
            elif kw == "ir":
                js.append(f"location.href={json.dumps(fmt(a[0]))}")
            elif kw == "cambiar":
                js.append(f"{e(a[0])}.textContent={json.dumps(fmt(a[1]))}")
            elif kw == "ocultar":
                js.append(f"{e(a[0])}.style.display='none'")
            elif kw == "aparecer":
                js.append(f"{e(a[0])}.style.display=''")
            elif kw == "alternar":
                js.append(f"(function(x){{x.style.display=x.style.display=='none'?'':'none'}})({e(a[0])})")
            elif kw == "sumar":
                if isinstance(a[1], (str, bool, list)):
                    raise RootError(f"línea {n.linea}: sumar necesita un número")
                js.append(f"(function(x){{x.textContent=(parseFloat(x.textContent)||0)+{fmt(a[1])}}})({e(a[0])})")
            elif kw == "fondo_de":
                js.append(f"{e(a[0])}.style.background={json.dumps(color(fmt(a[1])))}")
            elif kw == "color_de":
                js.append(f"{e(a[0])}.style.color={json.dumps(color(fmt(a[1])))}")
            elif kw == "copiar":
                js.append(f"{e(a[1])}.textContent={e(a[0])}.value")
        return ";".join(js)


# ----------------------------------------------------------- sitio completo

def cargar(src, base, visto, c):
    nodos = []
    for n in leer_nodos(src).hijos:
        kw, resto = partir(n.text)
        if kw == "usar":
            ruta = os.path.join(base, fmt(c.un_valor(resto, {}, n.linea, 'usa  usar "archivo.root"')))
            ruta = os.path.abspath(ruta)
            if ruta in visto:
                continue
            visto.add(ruta)
            try:
                with open(ruta, encoding="utf-8") as f:
                    sub = f.read()
            except OSError:
                raise RootError(f"línea {n.linea}: no encuentro el archivo '{ruta}'")
            nodos += cargar(sub, os.path.dirname(ruta), visto, c)
        else:
            nodos.append(n)
    return nodos


def compilar(src, base="."):
    """Devuelve {nombre_de_archivo: html}."""
    c = Compilador()
    nodos = cargar(src, base, set(), c)
    globales, paginas = {}, []
    for n in nodos:
        kw, resto = partir(n.text)
        if kw == "pagina":
            paginas.append(n)
        elif kw == "hacer":
            c.bloque([n], globales, nuevo_el())
        elif kw == "componente":
            m = re.match(r"^([^\W\d]\w*)((?:\s+[^\W\d]\w*)*)\s*$", resto)
            if not m:
                raise RootError(f"línea {n.linea}: usa  componente nombre parametro1 parametro2")
            if m.group(1) in RESERVADAS:
                raise RootError(f"línea {n.linea}: '{m.group(1)}' ya es una palabra de Root, elige otro nombre")
            c.componentes[m.group(1)] = (m.group(2).split(), n.hijos)
        elif kw == "estilo":
            nombre = resto.strip()
            if nombre in ("cuerpo", "pagina"):
                tag = "body"
            elif nombre in ELEMENTOS:
                tag = ELEMENTOS[nombre][0]
            else:
                raise RootError(f"línea {n.linea}: 'estilo' necesita un elemento, ej: estilo boton")
            normal, hover, movil = [], [], []
            c.estilos_hijos(n.hijos, globales, normal, hover, movil)
            if normal:
                c.css_global.append(f"{tag}{{{';'.join(normal)}}}")
            if hover:
                c.css_global.append(f"{tag}:hover{{{';'.join(hover)}}}")
            if movil:
                c.css_global.append(f"@media(max-width:600px){{{tag}{{{';'.join(movil)}}}}}")
        else:
            raise RootError(f"línea {n.linea}: en el nivel principal solo van: pagina, componente, hacer, estilo, usar")
    if not paginas:
        raise RootError('no hay ninguna  pagina "Título"')
    salida = {}
    for idx, pag in enumerate(paginas):
        resto = partir(pag.text)[1]
        m = re.match(r'^(.+?)\s+en\s+("[^"]*")\s*$', resto)
        c.css, c.cont, c.prof = [], 0, 0
        titulo = c.args(m.group(1) if m else resto, {}, pag.linea)
        titulo = fmt(titulo[0]) if titulo else "Mi página"
        if m:
            archivo = fmt(c.args(m.group(2), {}, pag.linea)[0])
            archivo = archivo if archivo.endswith(".html") else archivo + ".html"
        else:
            archivo = "index.html" if idx == 0 else slug(titulo) + ".html"
        if archivo in salida:
            raise RootError(f"línea {pag.linea}: dos páginas tienen el mismo archivo '{archivo}'")
        body = nuevo_el(meta=True)
        cuerpo = c.bloque(pag.hijos, dict(globales), body)
        meta = body["meta"]
        extra = ""
        head = ""
        if "descripcion" in meta:
            head += f'<meta name="description" content="{html.escape(meta["descripcion"], quote=True)}">'
        if "icono" in meta:
            svg = f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>{meta['icono']}</text></svg>"
            head += f'<link rel="icon" href="data:image/svg+xml,{urllib.parse.quote(svg)}">'
        if "fuente_google" in meta:
            fam = meta["fuente_google"]
            head += ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family='
                     f'{urllib.parse.quote_plus(fam)}:wght@400;700&display=swap">')
            extra = f"body{{font-family:'{fam}',system-ui,sans-serif}}"
        css = BASE_CSS + extra + "".join(c.css_global) + "".join(c.css)
        salida[archivo] = (
            f'<!DOCTYPE html>\n<html lang="{html.escape(meta.get("idioma", "es"), quote=True)}"><head>'
            '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{html.escape(titulo)}</title>{head}<style>{css}</style></head>"
            f"<body{c.atributos(body)}>{cuerpo}</body></html>\n"
        )
    return salida


# --------------------------------------------------------------------- CLI

PLANTILLA = '''// Sitio Root de ejemplo. Edítalo y pruébalo con:  python root.py run NOMBRE.root

estilo cuerpo
  fondo #12101f
  color blanco

estilo boton
  degradado morado rosa
  al_pasar
    opacidad 0.85

componente barra
  menu
    enlace "Inicio" "index.html"
    enlace "Contacto" "contacto.html"

componente servicio emoji nombre descripcion
  tarjeta
    titulo3 emoji + " " + nombre
    texto descripcion

pagina "Mi sitio Root"
  icono "🌱"
  descripcion "Sitio hecho con Root"
  barra
  cabecera
    centrar
    espacio 40
    degradado morado rosa
    redondo 16
    titulo "Hola, soy yo"
    texto "Esta página está hecha solo con código Root"
  seccion
    espacio 16
    subtitulo "Servicios"
    fila
      servicio "🎮" "Mods" "Mods para juegos"
      servicio "🌐" "Webs" "Páginas con Root"
  seccion
    subtitulo "Contador"
    texto "0"
      id "cont"
      tamano 40
    boton "+1"
      al_tocar
        sumar "cont" 1
  pie
    centrar
    texto "Hecho con Root 🌱"

pagina "Contacto" en "contacto"
  barra
  seccion
    espacio 16
    subtitulo "Escríbeme"
    formulario "https://formspree.io/f/TU_ID"
      columna
        ancho_max 400
        entrada "Tu nombre"
          nombre "nombre"
        entrada "Tu correo"
          tipo "email"
          nombre "correo"
        areatexto "Mensaje"
          nombre "mensaje"
        boton "Enviar"
'''


def leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return f.read()
    except OSError:
        raise RootError(f"no puedo abrir '{ruta}'")


def construir(ruta, destino=None):
    paginas = compilar(leer(ruta), os.path.dirname(os.path.abspath(ruta)))
    destino = destino or os.path.splitext(ruta)[0] + "_web"
    os.makedirs(destino, exist_ok=True)
    for nombre, contenido in paginas.items():
        with open(os.path.join(destino, nombre), "w", encoding="utf-8") as f:
            f.write(contenido)
    recursos = os.path.join(os.path.dirname(os.path.abspath(ruta)), "recursos")
    if os.path.isdir(recursos):
        shutil.copytree(recursos, os.path.join(destino, "recursos"), dirs_exist_ok=True)
    return destino, list(paginas)


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help", "ayuda"):
        print(__doc__)
        return 0
    if argv[1] in ("-v", "--version"):
        print("Root", VERSION)
        return 0
    cmd = argv[1]
    try:
        if len(argv) < 3:
            raise RootError("falta el archivo. Ejemplo: python root.py build sitio.root")
        ruta = argv[2]
        destino = argv[argv.index("-o") + 1] if "-o" in argv[3:] and argv.index("-o") + 1 < len(argv) else None
        if cmd == "nuevo":
            nombre = ruta if ruta.endswith(".root") else ruta + ".root"
            if os.path.exists(nombre):
                raise RootError(f"'{nombre}' ya existe")
            with open(nombre, "w", encoding="utf-8") as f:
                f.write(PLANTILLA)
            print("Creado", nombre)
        elif cmd == "check":
            p = compilar(leer(ruta), os.path.dirname(os.path.abspath(ruta)))
            print(f"Todo bien: {len(p)} página(s): " + ", ".join(p))
        elif cmd == "build":
            d, p = construir(ruta, destino)
            print(f"Sitio generado en {d}/ -> " + ", ".join(p))
        elif cmd == "run":
            d, _ = construir(ruta, destino)
            servir(d)
        else:
            raise RootError(f"no conozco el comando '{cmd}'")
    except RootError as e:
        print("Error de Root:", e)
        return 1
    return 0


def servir(carpeta, puerto=8000):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=carpeta)
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", puerto), handler) as srv:
        url = f"http://localhost:{puerto}"
        print("Root sirviendo en", url, "(Ctrl+C para parar)")
        try:
            webbrowser.open(url)
        except Exception:
            pass
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\nListo.")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
