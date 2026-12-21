"""Package the offline research modules from their existing source directories."""
from setuptools import setup
from setuptools.command.build_py import build_py


class ResearchBuild(build_py):
    def find_modules(self):
        return [("", name, source) for name, source in modules.items()]


modules = {f"megumi_{name}": f"methods/{folder}/megumi_{name}.py"
           for folder, name in (("core", "methods"), ("core", "budget"),
                                ("graph", "graph"), ("batch", "batch"), ("dynamic", "dynamic"))}
setup(py_modules=list(modules), cmdclass={"build_py": ResearchBuild})
