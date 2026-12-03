import unittest

from tracker.scrapers import parse_bigcommerce, parse_midwest

BIGCOMMERCE = '''
<li class="product"><article
  class="card "><img src="https://cdn11.bigcommerce.com/s-x/images/products/1/a.jpg?c=2">
  <h3 class="card-title"><a aria-label="x" href="https://shop.test/box/">2026 Topps Allen &amp; Ginter Baseball Hobby Box</a></h3>
  <span data-product-non-sale-price-without-tax class="price">$1,249.99</span>
  <span data-product-price-without-tax class="price">$1,199.99</span><a>Add to Cart</a></article></li>
<li class="product"><article class="card "><h3 class="card-title"><a href="https://shop.test/sold/">Sold Box</a></h3>
  <span data-product-price-without-tax>$20</span><a>Out of stock</a></article></li>
<li class="product"><article class="card "><h3 class="card-title"><a href="https://shop.test/range/">Box or Pack</a></h3>
  <span data-product-price-without-tax>$5.00 - $90.00</span><a>Choose Options</a></article></li>'''

MIDWEST = '''
<article class="c"><h2 class="t"><a href="/products/a-box">2023/24 Upper Deck Series 2 Hockey Hobby Box</a></h2>
  <span class="m_price__Wo3Ff">$209.95</span><span class="m_stock__CM3Il">In stock</span></article>
<article class="c"><h2 class="t"><a href="/products/b-box">B Box</a></h2>
  <span class="m_price__Wo3Ff">$9.95</span><span class="m_stock__CM3Il">Out of stock</span></article>'''


class PageReaderTest(unittest.TestCase):
    def test_bigcommerce(self):
        first, sold = parse_bigcommerce(BIGCOMMERCE)  # a price range isn't one box, so it's skipped
        self.assertEqual((first["title"], first["price"], first["regular"], first["in_stock"]),
                         ("2026 Topps Allen & Ginter Baseball Hobby Box", 1199.99, 1249.99, True))
        self.assertEqual((sold["price"], sold["regular"], sold["in_stock"]), (20.0, None, False))

    def test_midwest(self):
        a, b = parse_midwest(MIDWEST)
        self.assertEqual((a["url"], a["price"], a["in_stock"]), ("https://www.midwestcards.com/products/a-box", 209.95, True))
        self.assertFalse(b["in_stock"])


if __name__ == "__main__":
    unittest.main()
