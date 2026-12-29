
from fastapi import Request
from fastapi.routing import APIRoute


class LoggingRoute(APIRoute):

    def get_route_handler(self):

        original_handler = super().get_route_handler()

        async def custom_handler(request: Request):

            request.state.route_template = self.path

            return await original_handler(request)

        return custom_handler
