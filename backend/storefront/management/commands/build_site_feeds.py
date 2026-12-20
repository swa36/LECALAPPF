from time import monotonic

from django.core.management.base import BaseCommand

from storefront.feeds import FEED_FILES, build_site_feeds, feed_file


class Command(BaseCommand):
    help = "Собирает товарные фиды сайта: Яндекс (Директ, Бизнес) и Google Merchant Center."

    def handle(self, *args, **options):
        started = monotonic()
        count = build_site_feeds()
        self.stdout.write(f"Предложений: {count}, за {monotonic() - started:.1f} с")
        for kind in FEED_FILES:
            path = feed_file(kind)
            self.stdout.write(f"  {kind}: {path} ({path.stat().st_size / 1024 / 1024:.1f} МБ)")
