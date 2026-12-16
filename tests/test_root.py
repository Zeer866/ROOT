import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from root import compilar, RootError, slug

EJ = os.path.join(os.path.dirname(__file__), "..", "ejemplos")


def uno(src):
    return compilar(src)["index.html"]


class TestRoot(unittest.TestCase):
    def test_basico(self):
        h = uno('pagina "X"\n  titulo "Hola"\n')
        self.assertIn("<h1>Hola</h1>", h)
        self.assertIn("<title>X</title>", h)

    def test_variables_y_suma(self):
        self.assertIn("<p>n=6</p>", uno('pagina "X"\n  hacer a = 2\n  texto "n=" + (a * 3)\n'))

    def test_repetir(self):
        self.assertIn("<p>1</p><p>2</p><p>3</p>", uno('pagina "X"\n  repetir 3 veces como i\n    texto i\n'))

    def test_para_cada(self):
        h = uno('pagina "X"\n  lista\n    para cada f en ["a", "b"]\n      item f\n')
        self.assertIn("<ul><li>a</li><li>b</li></ul>", h)

    def test_si_sino(self):
        h = uno('pagina "X"\n  si 1 > 2\n    texto "a"\n  sino\n    texto "b"\n')
        self.assertIn("<p>b</p>", h)
        self.assertNotIn("<p>a</p>", h)

    def test_estilo_y_color(self):
        self.assertIn("background:#e53935", uno('pagina "X"\n  fondo rojo\n'))

    def test_degradado_y_sombra(self):
        h = uno('pagina "X"\n  caja\n    degradado rosa morado\n    sombra\n')
        self.assertIn("linear-gradient", h)
        self.assertIn("box-shadow", h)

    def test_hover_y_celular(self):
        h = uno('pagina "X"\n  caja\n    al_pasar\n      fondo rojo\n    en_celular\n      tamano 10\n')
        self.assertIn(".r1:hover{background:#e53935}", h)
        self.assertIn("@media(max-width:600px){.r1{font-size:10px}}", h)

    def test_estilo_global(self):
        self.assertIn("button{background:#e53935}", uno('estilo boton\n  fondo rojo\npagina "X"\n  boton "a"\n'))

    def test_componente_con_contenido(self):
        src = ('componente marco t\n  caja\n    titulo t\n    contenido\n'
               'pagina "X"\n  marco "Hola"\n    texto "dentro"\n')
        self.assertIn("<div><h1>Hola</h1><p>dentro</p></div>", uno(src))

    def test_varias_paginas(self):
        p = compilar('pagina "Inicio"\n  texto "a"\npagina "Sobre Mí" en "sobre"\n  texto "b"\npagina "Más cosas"\n  texto "c"\n')
        self.assertEqual(list(p), ["index.html", "sobre.html", "mas-cosas.html"])

    def test_meta(self):
        h = uno('pagina "X"\n  icono "🌱"\n  descripcion "hola"\n  idioma "en"\n')
        self.assertIn('lang="en"', h)
        self.assertIn('name="description"', h)
        self.assertIn('rel="icon"', h)

    def test_formulario(self):
        h = uno('pagina "X"\n  formulario "u"\n    entrada "n"\n      nombre "a"\n      requerido\n')
        self.assertIn('<form action="u" method="post">', h)
        self.assertIn('name="a"', h)
        self.assertIn(" required", h)

    def test_acciones(self):
        h = uno('pagina "X"\n  boton "ok"\n    al_tocar\n      sumar "c" 2\n      ocultar "z"\n')
        self.assertIn("onclick=", h)
        self.assertIn("parseFloat", h)
        self.assertIn("display=&#x27;none&#x27;", h)

    def test_escapa_html(self):
        self.assertIn("&lt;b&gt;", uno('pagina "X"\n  texto "<b>"\n'))

    def test_errores(self):
        malos = ['pagina "X"\n  texto nada\n', 'pagina "X"\n  loquesea\n', 'texto "a"\n',
                 'pagina "X"\n  texto 1 / 0\n', 'pagina "X"\n  sino\n', 'hacer a = 1\n',
                 'componente caja\n  texto "a"\npagina "X"\n', 'pagina "X"\n  fondo\n',
                 'pagina "X"\n  caja\n    icono "a"\n', 'pagina "X"\n  boton "a"\n    al_tocar\n      volar "x"\n',
                 'pagina "A"\n  texto "a"\npagina "B" en "index"\n  texto "b"\n',
                 'pagina "X"\n  para cada x en 5\n    texto x\n']
        for src in malos:
            with self.assertRaises(RootError, msg=src):
                compilar(src)

    def test_slug(self):
        self.assertEqual(slug("Sobre Mí!"), "sobre-mi")

    def test_ejemplos(self):
        for f in os.listdir(EJ):
            if f.endswith(".root"):
                with open(os.path.join(EJ, f), encoding="utf-8") as fh:
                    self.assertTrue(compilar(fh.read(), EJ), f)

    def test_sitio_principal(self):
        with open(os.path.join(EJ, "..", "sitio.root"), encoding="utf-8") as fh:
            self.assertEqual(list(compilar(fh.read())), ["index.html", "contacto.html"])


if __name__ == "__main__":
    unittest.main()
