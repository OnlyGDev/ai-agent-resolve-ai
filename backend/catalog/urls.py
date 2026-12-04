from django.urls import path
from .apis import CategoryList, ProductList

urlpatterns = [
    path("categories/", CategoryList.as_view(), name="category-list"),
    path("products/", ProductList.as_view(), name="product-list"),
]
