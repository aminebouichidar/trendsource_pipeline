#!/bin/bash

echo "================================================"
echo "Made.com Complete Scraper - Two Phase Execution"
echo "================================================"
echo

echo "[PHASE 1] Starting URL collection..."
echo "Command: python3 main.py -c made.json --urls-only"
echo
python3 main.py -c made.json --urls-only

# Check if the first command succeeded
if [ $? -ne 0 ]; then
    echo
    echo "❌ ERROR: URL collection failed with error code $?"
    echo "Please check the logs and try again."
    read -p "Press Enter to exit..."
    exit $?
fi

echo
echo "✅ URL collection completed successfully!"
echo
echo "[PHASE 2] Starting product details scraping..."
echo "Command: python3 main.py -c made.json --details-only"
echo
python3 main.py -c made.json --details-only

# Check if the second command succeeded
if [ $? -ne 0 ]; then
    echo
    echo "❌ ERROR: Product details scraping failed with error code $?"
    echo "URLs were collected successfully, you can retry phase 2 later."
    read -p "Press Enter to exit..."
    exit $?
fi

echo
echo "================================================"
echo "🎉 SCRAPING COMPLETED SUCCESSFULLY!"
echo "================================================"
echo "Both phases completed:"
echo "✅ Phase 1: URL Collection"
echo "✅ Phase 2: Product Details Scraping"
echo
echo "Check your output files:"
echo "- scraped_data.csv"
echo "- scraped_data.json" 
echo "- scraper.log"
echo
read -p "Press Enter to exit..."