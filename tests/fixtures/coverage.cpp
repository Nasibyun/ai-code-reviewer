class Solution {
public:
    int minLights(vector<int>& lights) {
        int n = lights.size();
        vector<int> d(n+1, 0);
        int ans = 0;

        for(int i=0; i<n; i++){
            if(lights[i] > 0){
                int l = max(0, i-lights[i]);
                int r = min(n-1, i+lights[i]);

                d[l]++;
                d[r+1]--;
            }
        }

        int sum = 0, ok = -1;
        for(int i=0; i<n; i++){
            sum += d[i];

            if(sum == 0 && i > ok){
                sum++;
                ok = i+2;
            }
        }
        return sum;
    }
};
