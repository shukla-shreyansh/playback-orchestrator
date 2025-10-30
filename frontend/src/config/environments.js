// Environment configuration for different deployment stages
const environments = {
  development: {
    name: 'Development',
    apiBaseUrl: 'http://localhost:8000',
    wsBaseUrl: 'ws://localhost:8000',
    defaultContentIds: ['live-content-1', 'live-content-2'],
    provider: {
      apiUrl: 'https://api.example.com',
      defaultHeaders: {
        'sec-ch-ua-platform': '"macOS"',
        'Referer': 'https://www.example.com/',
        'app_version': '3.6.30',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
      }
    },
    features: {
      mockData: true,
      debugMode: true,
      slackAlerts: false
    }
  },
  preprod: {
    name: 'Pre-Production',
    apiBaseUrl: 'https://preprod-api.example.com',
    wsBaseUrl: 'wss://preprod-api.example.com',
    defaultContentIds: ['live-content-1', 'live-content-2'],
    provider: {
      apiUrl: 'https://preprod-api.example.com',
      defaultHeaders: {
        'sec-ch-ua-platform': '"macOS"',
        'Referer': 'https://preprod.example.com/',
        'app_version': '3.6.30',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
      }
    },
    features: {
      mockData: false,
      debugMode: true,
      slackAlerts: true
    }
  },
  production: {
    name: 'Production',
    apiBaseUrl: 'https://api.example.com',
    wsBaseUrl: 'wss://api.example.com',
    defaultContentIds: ['live-content-1', 'live-content-2'],
    provider: {
      apiUrl: 'https://api.example.com',
      defaultHeaders: {
        'sec-ch-ua-platform': '"macOS"',
        'Referer': 'https://www.example.com/',
        'app_version': '3.6.30',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
      }
    },
    features: {
      mockData: false,
      debugMode: false,
      slackAlerts: true
    }
  }
};

// Get current environment from environment variable or default to development
const getCurrentEnvironment = () => {
  const env = process.env.REACT_APP_ENV || process.env.NODE_ENV || 'development';

  // Map NODE_ENV values to our environment keys
  const envMapping = {
    'development': 'development',
    'staging': 'preprod',
    'production': 'production',
    'preprod': 'preprod',
    'prod': 'production',
    'dev': 'development'
  };

  const mappedEnv = envMapping[env.toLowerCase()] || 'development';
  return environments[mappedEnv] || environments.development;
};

// Get configuration for current environment
export const getConfig = () => {
  const config = getCurrentEnvironment();

  // Allow environment variable overrides
  return {
    ...config,
    apiBaseUrl: process.env.REACT_APP_API_BASE_URL || config.apiBaseUrl,
    wsBaseUrl: process.env.REACT_APP_WS_BASE_URL || config.wsBaseUrl,
    environment: process.env.REACT_APP_ENV || 'development'
  };
};

// Export environments for settings/admin use
export { environments };
export default getConfig;
