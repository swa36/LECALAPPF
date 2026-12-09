from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StorefrontPagination(PageNumberPagination):
    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 96

    def get_paginated_response(self, data, **extra):
        return Response({
            "count": self.page.paginator.count,
            "page": self.page.number,
            "pages": self.page.paginator.num_pages,
            "results": data,
            **extra,
        })

    def get_paginated_response_schema(self, schema, **extra):
        properties = {
            "count": {"type": "integer"},
            "page": {"type": "integer"},
            "pages": {"type": "integer"},
            "results": schema,
            **extra,
        }
        return {
            "type": "object",
            "required": list(properties),
            "properties": properties,
        }
