#!/usr/bin/env python3
"""Root - lenguaje para crear páginas web de forma fácil.

Compilador: lee archivos .root y genera páginas web (HTML + CSS).
Uso:
    python root.py run archivo.root      -> compila y abre un servidor local
    python root.py build archivo.root    -> genera archivo.html
    python root.py check archivo.root    -> solo revisa errores
    python root.py nuevo nombre          -> crea nombre.root de ejemplo
"""
import functools
import html
import http.server
import json
import os
import re
import socketserver
import sys
import webbrowser

VERSION = "0.1.0"


class RootError(Exception):
    pass


COLORES = {
    "rojo": "#e53935", "azul": "#1e88e5", "verde": "#43a047",
    "amarillo": "#fdd835", "naranja": "#fb8c00", "morado": "#8e24aa",
    "rosa": "#ec407a", "negro": "#111111", "blanco": "#ffffff",
    "gris": "#9e9e9e", "celeste": "#4fc3f7", "cafe": "#6d4c41",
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
    return str(v)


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
    r'|(?P<op>==|!=|<=|>=|[-+*/<>()]))'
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
                if type(a) != type(b) or isinstance(a, bool):
                    self.err("no se pueden comparar cosas de distinto tipo")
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
        self.err(f"no esperaba '{val}'")

    def num(self, v):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            self.err("esa operación solo funciona con números")
        return v


# --------------------------------------------------------------- compilador

PROPS = {
    "fondo": lambda v: f"background:{color(v)}",
    "color": lambda v: f"color:{color(v)}",
    "tamano": lambda v: f"font-size:{px(v)}",
    "ancho": lambda v: f"width:{px(v)}",
    "alto": lambda v: f"height:{px(v)}",
    "redondo": lambda v: f"border-radius:{px(v)}",
    "espacio": lambda v: f"padding:{px(v)}",
    "margen": lambda v: f"margin:{px(v)}",
    "borde": lambda v: f"border:2px solid {color(v)}",
    "fuente": lambda v: f"font-family:{v}",
}
FLAGS = {
    "negrita": "font-weight:bold",
    "cursiva": "font-style:italic",
    "subrayado": "text-decoration:underline",
    "centrar": "text-align:center",
}
ELEMENTOS = {
    "titulo": "h1", "subtitulo": "h2", "texto": "p", "boton": "button",
    "enlace": "a", "imagen": "img", "entrada": "input", "caja": "div",
    "linea": "hr",
}
VACIOS = {"img", "input", "hr"}

BASE_CSS = (
    "*{box-sizing:border-box}"
    "body{font-family:system-ui,sans-serif;margin:0;padding:16px;line-height:1.5}"
    "img{max-width:100%}"
    "button{font-size:1rem;padding:10px 18px;border:0;border-radius:8px;"
    "background:#8e24aa;color:#fff;cursor:pointer}"
    "input{font-size:1rem;padding:10px;border:1px solid #bbb;border-radius:8px}"
)


class Compilador:
    def args(self, resto, env, linea):
        if not resto.strip():
            return []
        e = Expr(tokenizar(resto, linea), env, linea)
        valores = []
        while not e.fin():
            valores.append(e.expr())
        return valores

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
                v = self.args(m.group(2), env, n.linea)
                if len(v) != 1:
                    raise RootError(f"línea {n.linea}: falta o sobra un valor")
                env[m.group(1)] = v[0]
            elif kw == "repetir":
                m = re.match(r"^(.+?)\s+veces(?:\s+como\s+([^\W\d]\w*))?$", resto)
                if not m:
                    raise RootError(f"línea {n.linea}: usa  repetir 3 veces  o  repetir 3 veces como i")
                v = self.args(m.group(1), env, n.linea)
                if len(v) != 1 or isinstance(v[0], (str, bool)):
                    raise RootError(f"línea {n.linea}: repetir necesita un número")
                if v[0] > 10000:
                    raise RootError(f"línea {n.linea}: máximo 10000 repeticiones")
                for k in range(int(v[0])):
                    if m.group(2):
                        env[m.group(2)] = k + 1
                    partes.append(self.bloque(n.hijos, env, el))
            elif kw == "si":
                v = self.args(resto, env, n.linea)
                if len(v) != 1:
                    raise RootError(f"línea {n.linea}: la condición no se entiende")
                sino = None
                if i + 1 < len(nodos) and nodos[i + 1].text == "sino":
                    sino = nodos[i + 1]
                    i += 1
                if verdad(v[0]):
                    partes.append(self.bloque(n.hijos, env, el))
                elif sino:
                    partes.append(self.bloque(sino.hijos, env, el))
            elif kw == "sino":
                raise RootError(f"línea {n.linea}: 'sino' va justo después de un 'si'")
            elif kw in PROPS:
                if not resto.strip():
                    raise RootError(f"línea {n.linea}: '{kw}' necesita un valor")
                val = resto.strip()
                if val in env:
                    val = fmt(env[val])
                el["style"].append(PROPS[kw](val))
            elif kw in FLAGS:
                el["style"].append(FLAGS[kw])
            elif kw == "id":
                el["attrs"]["id"] = fmt(self.args(resto, env, n.linea)[0])
            elif kw == "al_tocar":
                el["onclick"] = self.acciones(n.hijos, env)
            elif kw in ELEMENTOS:
                partes.append(self.elemento(n, kw, resto, env))
            else:
                raise RootError(f"línea {n.linea}: no conozco '{kw}'")
            i += 1
        return "".join(partes)

    def elemento(self, n, kw, resto, env):
        tag = ELEMENTOS[kw]
        args = self.args(resto, env, n.linea)
        el = {"style": [], "attrs": {}, "onclick": None}
        inner = self.bloque(n.hijos, env, el)
        texto = ""
        if kw == "enlace":
            if len(args) < 2:
                raise RootError(f'línea {n.linea}: usa  enlace "texto" "https://..."')
            texto = fmt(args[0])
            el["attrs"]["href"] = fmt(args[1])
        elif kw == "imagen":
            if not args:
                raise RootError(f'línea {n.linea}: usa  imagen "foto.png"')
            el["attrs"]["src"] = fmt(args[0])
            el["attrs"]["alt"] = fmt(args[1]) if len(args) > 1 else ""
        elif kw == "entrada":
            if args:
                el["attrs"]["placeholder"] = fmt(args[0])
        elif args:
            texto = fmt(args[0])
        attrs = ""
        if el["style"]:
            attrs += f' style="{html.escape(";".join(el["style"]), quote=True)}"'
        if el["onclick"]:
            attrs += f' onclick="{html.escape(el["onclick"], quote=True)}"'
        for k, v in el["attrs"].items():
            attrs += f' {k}="{html.escape(v, quote=True)}"'
        if tag in VACIOS:
            return f"<{tag}{attrs}>"
        return f"<{tag}{attrs}>{html.escape(texto)}{inner}</{tag}>"

    def acciones(self, nodos, env):
        js = []
        for n in nodos:
            kw, resto = partir(n.text)
            a = self.args(resto, env, n.linea)
            need = {"mostrar": 1, "ir": 1, "cambiar": 2}.get(kw)
            if need is None:
                raise RootError(f"línea {n.linea}: acción '{kw}' desconocida (usa mostrar, ir, cambiar)")
            if len(a) < need:
                raise RootError(f"línea {n.linea}: a '{kw}' le faltan valores")
            if kw == "mostrar":
                js.append(f"alert({json.dumps(fmt(a[0]))})")
            elif kw == "ir":
                js.append(f"location.href={json.dumps(fmt(a[0]))}")
            else:
                js.append(f"document.getElementById({json.dumps(fmt(a[0]))}).textContent={json.dumps(fmt(a[1]))}")
        return ";".join(js)


def compilar(src):
    raiz = leer_nodos(src)
    paginas = [n for n in raiz.hijos if partir(n.text)[0] == "pagina"]
    if len(paginas) != 1 or len(raiz.hijos) != 1:
        raise RootError('el archivo debe tener una sola  pagina "Título"  al inicio')
    pag = paginas[0]
    c = Compilador()
    env = {}
    titulo = c.args(partir(pag.text)[1], env, pag.linea)
    titulo = fmt(titulo[0]) if titulo else "Mi página"
    body = {"style": [], "attrs": {}, "onclick": None}
    cuerpo = c.bloque(pag.hijos, env, body)
    estilo = f' style="{html.escape(";".join(body["style"]), quote=True)}"' if body["style"] else ""
    return (
        '<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(titulo)}</title><style>{BASE_CSS}</style></head>"
        f"<body{estilo}>{cuerpo}</body></html>\n"
    )


# --------------------------------------------------------------------- CLI

PLANTILLA = '''pagina "Mi primera página Root"
  fondo #1a1a2e
  color blanco
  centrar

  hacer nombre = "mundo"
  titulo "Hola " + nombre
  texto "Esta página está hecha con Root"

  boton "Tócame"
    al_tocar
      mostrar "¡Funciona!"
'''


def leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return f.read()
    except OSError:
        raise RootError(f"no puedo abrir '{ruta}'")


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
            raise RootError("falta el archivo. Ejemplo: python root.py build pagina.root")
        ruta = argv[2]
        if cmd == "nuevo":
            nombre = ruta if ruta.endswith(".root") else ruta + ".root"
            if os.path.exists(nombre):
                raise RootError(f"'{nombre}' ya existe")
            with open(nombre, "w", encoding="utf-8") as f:
                f.write(PLANTILLA)
            print("Creado", nombre)
        elif cmd in ("build", "check", "run"):
            salida = compilar(leer(ruta))
            if cmd == "check":
                print("Todo bien, sin errores.")
            elif cmd == "build":
                dest = os.path.splitext(ruta)[0] + ".html"
                with open(dest, "w", encoding="utf-8") as f:
                    f.write(salida)
                print("Generado", dest)
            else:
                servir(salida)
        else:
            raise RootError(f"no conozco el comando '{cmd}'")
    except RootError as e:
        print("Error de Root:", e)
        return 1
    return 0


def servir(salida, puerto=8000):
    carpeta = os.path.join(os.getcwd(), "_root_salida")
    os.makedirs(carpeta, exist_ok=True)
    with open(os.path.join(carpeta, "index.html"), "w", encoding="utf-8") as f:
        f.write(salida)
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
