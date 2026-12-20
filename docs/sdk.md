# Python SDK

```python
from uemw.examples import example
from uemw.sdk import Simulation
from uemw.postprocessing import probe, statistics

model = example('thermal')
model['mesh'] = {'nx': 32, 'ny': 32}
simulation = Simulation(model)
mesh = simulation.mesh()
result = simulation.solve()
print(probe(result, 'temperature', .5, .5))
print(statistics(result))
simulation.export(result, 'thermal-fields.npz')
```

Construct `uemw.contracts.Model` for typed nested geometry, mesh and solver settings, or validate a dictionary via `Model.model_validate`. Materials and boundary values are explicit SI mappings because different physics require different properties. `Engine(data_directory)` adds durable asynchronous runs with `submit`, `status`, `cancel`, and `result`; use a context manager to close the worker. Only one executor may own a directory. `solve(cancel=callable)` supports cooperative in-process cancellation.
