import json, re

# Let's see what happens if we print the full recovery response
from src.agent.agent_loop import _extract_all_tool_calls

text = """<tool_call>{"name": "complete_discovery", "input": {"summary": "The Good Bug (thegoodbug.com) is a Shopify-based e-commerce website selling probiotic supplements and gut health products. The site features a comprehensive product catalog including Daily Probiotics, Prebiotic Fibers, Effervescent tablets, Post Meal Digestive Mints, Super Bundles, Detox Shots, and Ferments. Key user flows identified: product browsing with category filters, product detail pages with variant selection (size/type), add to cart, cart management (quantity update, remove items), checkout process, user account management (login/logout, order history, addresses), newsletter subscription, and a Gut Test quiz feature. The site also includes a referral program, blog (Gut Academy), contact page, and policy pages. Multiple third-party integrations present including WebEngage, Hotjar, Shopflo, Snapmint, and Tazoh shoppable videos. Console shows numerous JavaScript errors related to analytics, tracking, and third-party\n"""

print(_extract_all_tool_calls(text))
