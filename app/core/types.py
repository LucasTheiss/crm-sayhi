from typing import Annotated

from pydantic import StringConstraints

# tira os espaços das pontas antes de medir: nome só com espaços dá 422
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
