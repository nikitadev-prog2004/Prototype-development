from .ozon import OzonAdapter
from .wildberries import WildberriesAdapter

# Новая площадка = новый адаптер в этом списке + строка в справочнике marketplaces
ADAPTERS = {adapter.code: adapter for adapter in (OzonAdapter(), WildberriesAdapter())}
