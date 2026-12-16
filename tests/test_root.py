import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from root import compilar, RootError


class TestRoot(unittest.TestCase):
    def test_basico(self):
        h = compilar('pagina "X"\n  titulo "Hola"\n')
        self.assertIn("<h1>Hola</h1>", h)
        self.assertIn("<title>X</title>", h)

    def test_variables_y_suma(self):
        h = compilar('pagina "X"\n  hacer a = 2\n  texto "n=" + (a * 3)\n')
        self.assertIn("<p>n=6</p>", h)

    def test_repetir(self):
        h = compilar('pagina "X"\n  repetir 3 veces como i\n    texto i\n')
        self.assertIn("<p>1</p><p>2</p><p>3</p>", h)

    def test_si_sino(self):
        h = compilar('pagina "X"\n  si 1 > 2\n    texto "a"\n  sino\n    texto "b"\n')
        self.assertIn("<p>b</p>", h)
        self.assertNotIn("<p>a</p>", h)

    def test_estilo_y_color(self):
        h = compilar('pagina "X"\n  fondo rojo\n')
        self.assertIn("background:#e53935", h)

    def test_escapa_html(self):
        h = compilar('pagina "X"\n  texto "<b>"\n')
        self.assertIn("&lt;b&gt;", h)

    def test_evento(self):
        h = compilar('pagina "X"\n  boton "ok"\n    al_tocar\n      mostrar "hi"\n')
        self.assertIn("onclick=", h)
        self.assertIn("alert(", h)

    def test_errores(self):
        for src in ['pagina "X"\n  texto nada\n', 'pagina "X"\n  loquesea\n', 'texto "a"\n',
                    'pagina "X"\n  texto 1 / 0\n', 'pagina "X"\n  sino\n']:
            with self.assertRaises(RootError):
                compilar(src)

    def test_ejemplos(self):
        base = os.path.join(os.path.dirname(__file__), "..", "ejemplos")
        for f in os.listdir(base):
            with open(os.path.join(base, f), encoding="utf-8") as fh:
                compilar(fh.read())


if __name__ == "__main__":
    unittest.main()
