import http from 'k6/http';
import { check, sleep } from 'k6';
import { Trend, Rate, Counter } from 'k6/metrics';

/**
 * Custom metrics for Google search test
 * Tên metric phải match với pattern: {function_name}_success_rate
 */
const searchSuccessRate = new Rate('search_google_success_rate');  // ✅ Đổi từ 'google_search_success_rate'
const searchTotalTime = new Trend('search_google_total_time');     // ✅ Đổi từ 'google_search_total_time'
const searchCounter = new Counter('search_google_count');           // ✅ Đổi từ 'google_search_count'

/**
 * Test Google search functionality
 * Simulates searching for 'Porsche 911' on Google
 */
export function testGoogleSearch() {
    const testStartTime = Date.now();
    
    console.log('Starting Google search test for: Porsche 911');
    
    try {
        // Step 1: Access Google homepage
        console.log('Step 1: Accessing Google homepage...');
        const homeResponse = http.get('https://www.google.com', {
            headers: {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.9',
            },
            tags: { name: 'google_homepage' }
        });
        
        const homeSuccess = check(homeResponse, {
            'Homepage loaded successfully': (r) => r.status === 200,
            'Homepage response time < 2s': (r) => r.timings.duration < 2000,
            'Homepage contains search box': (r) => r.body.includes('Search') || r.body.includes('search'),
        });
        
        if (!homeSuccess) {
            console.error('Failed to load Google homepage');
            searchSuccessRate.add(0);
            searchCounter.add(1);
            return;
        }
        
        console.log(`Google homepage loaded (${homeResponse.timings.duration.toFixed(2)}ms)`);
        sleep(1);
        
        // Step 2: Perform search
        console.log('Step 2: Performing search for "Porsche 911"...');
        const searchResponse = http.get('https://www.google.com/search', {
            params: {
                q: 'Porsche 911',
                hl: 'en',
            },
            headers: {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.9',
                'Referer': 'https://www.google.com/',
            },
            tags: { name: 'google_search' }
        });
        
        const searchSuccess = check(searchResponse, {
            'Search completed successfully': (r) => r.status === 200,
            'Search response time < 3s': (r) => r.timings.duration < 3000,
            'Search results contain "Porsche"': (r) => r.body.toLowerCase().includes('porsche'),
            'Search results contain "911"': (r) => r.body.toLowerCase().includes('911'),
            'Search results page loaded': (r) => r.body.includes('search') || r.body.includes('result'),
        });
        
        if (!searchSuccess) {
            console.error('Search failed or results not as expected');
            searchSuccessRate.add(0);
        } else {
            console.log(`Search completed successfully (${searchResponse.timings.duration.toFixed(2)}ms)`);
            searchSuccessRate.add(1);
        }
        
        // Step 3: Calculate total time
        const totalTime = Date.now() - testStartTime;
        searchTotalTime.add(totalTime);
        searchCounter.add(1);
        
        console.log(`Total search test time: ${totalTime.toFixed(2)}ms`);
        console.log('Google search test completed successfully');
        
        sleep(1);
        
    } catch (error) {
        console.error(`Error during Google search test: ${error.message}`);
        searchSuccessRate.add(0);
        searchCounter.add(1);
        
        const totalTime = Date.now() - testStartTime;
        searchTotalTime.add(totalTime);
    }
}

/**
 * Default export for k6 execution
 */
export default function() {
    testGoogleSearch();
}