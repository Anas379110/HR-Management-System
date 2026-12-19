"""Create missing HR tables only when explicitly invoked by an operator."""
from .db import Base, engine
from . import models  # Register mappings with Base.metadata.


def initialize():
    Base.metadata.create_all(engine)


if __name__ == "__main__":
    initialize()
